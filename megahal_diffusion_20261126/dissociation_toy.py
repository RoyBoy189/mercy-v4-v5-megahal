# %% [markdown]
# # MegaHAL-style dissociation for continuous diffusion (2D toy)
#
# This is a first, falsifiable test of one idea: when a continuous diffusion sampler
# collapses into one basin, jumping to a *retrieved, on-manifold* state (a state the
# model itself produced earlier) escapes the collapse better than jumping to fresh
# prior noise, without hurting sample quality.
#
# Arms:
# - `vanilla`: no intervention.
# - `noise`: add Gaussian noise to every particle at a collapse checkpoint.
# - `random`: replace a fraction of particles with fresh prior noise (off-manifold).
# - `memory_near`: replace with the nearest stored state at the same timestep.
# - `memory_rand`: replace with a random stored state at the same timestep.
# - `memory_far`: replace with the farthest of a random pool of stored states.
#
# The memory is built only from the model's own vanilla samples (no training data,
# no labels, no gold). Modes are used for scoring and logging, never for retrieval.
#
# Two regimes:
# - `prior`: standard sampling from N(0, I).
# - `narrow`: a warm start in one basin; this is the stress test for escape.

# %%
from __future__ import annotations

import argparse
import json
import math
import os
import time
from collections import defaultdict
from dataclasses import asdict, dataclass

import numpy as np
import torch
import torch.nn as nn


# %%
@dataclass
class Config:
    modes: int = 8
    radius: float = 2.0
    data_std: float = 0.15
    n_train: int = 200_000
    train_steps: int = 4000
    batch: int = 1024
    lr: float = 2e-3
    hidden: int = 128
    t_dim: int = 32
    T: int = 200
    n_steps: int = 50
    n_particles: int = 512
    warmup_runs: int = 12
    eval_runs: int = 10
    mem_cap_per_t: int = 2048
    mem_stride: int = 2
    frac: float = 0.25
    collapse_threshold: float = 0.45
    trigger_min_frac: float = 0.45
    trigger_max_frac: float = 0.92
    max_interventions: int = 3
    noise_sigma: float = 0.25
    narrow_t_frac: float = 0.55
    narrow_noise: float = 0.5
    seed: int = 0
    device: str = "auto"
    out: str = "out"
    plot: bool = True


def set_seed(seed: int) -> None:
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


# %%
def make_data(cfg: Config, device: torch.device):
    """8 (or cfg.modes) Gaussians on a circle, normalized to unit global std."""
    angles = torch.arange(cfg.modes, dtype=torch.float32) * (2.0 * math.pi / cfg.modes)
    centers = torch.stack([cfg.radius * torch.cos(angles), cfg.radius * torch.sin(angles)], dim=1)
    idx = torch.randint(0, cfg.modes, (cfg.n_train,))
    x = centers[idx] + cfg.data_std * torch.randn(cfg.n_train, 2)
    scale = float(x.std().item())
    return (x / scale).to(device), (centers / scale).to(device), scale


# %%
class Schedule:
    def __init__(self, T: int, beta_start: float = 1e-4, beta_end: float = 0.02):
        self.T = T
        self.beta = torch.linspace(beta_start, beta_end, T)
        self.alpha = 1.0 - self.beta
        self.abar = torch.cumprod(self.alpha, dim=0)

    def to(self, device: torch.device) -> "Schedule":
        self.beta = self.beta.to(device)
        self.alpha = self.alpha.to(device)
        self.abar = self.abar.to(device)
        return self

    def q_sample(self, x0: torch.Tensor, t: torch.Tensor, eps: torch.Tensor) -> torch.Tensor:
        a = self.abar[t].sqrt().unsqueeze(-1)
        b = (1.0 - self.abar[t]).sqrt().unsqueeze(-1)
        return a * x0 + b * eps


# %%
class Denoiser(nn.Module):
    def __init__(self, dim: int = 2, hidden: int = 128, t_dim: int = 32):
        super().__init__()
        assert t_dim % 2 == 0
        self.t_dim = t_dim
        self.register_buffer("freqs", torch.exp(torch.linspace(0.0, math.log(1000.0), t_dim // 2)))
        self.net = nn.Sequential(
            nn.Linear(dim + t_dim, hidden),
            nn.SiLU(),
            nn.Linear(hidden, hidden),
            nn.SiLU(),
            nn.Linear(hidden, dim),
        )

    def forward(self, x: torch.Tensor, t: torch.Tensor) -> torch.Tensor:
        t = t.float()
        args = t[:, None] * self.freqs[None, :]
        emb = torch.cat([torch.sin(args), torch.cos(args)], dim=-1)
        return self.net(torch.cat([x, emb], dim=-1))


# %%
def train(model: Denoiser, sched: Schedule, data: torch.Tensor, cfg: Config):
    model.train()
    opt = torch.optim.Adam(model.parameters(), lr=cfg.lr)
    n = data.shape[0]
    losses = []
    started = time.time()
    for step in range(cfg.train_steps):
        idx = torch.randint(0, n, (cfg.batch,), device=data.device)
        x0 = data[idx]
        t = torch.randint(0, sched.T, (cfg.batch,), device=data.device)
        eps = torch.randn_like(x0)
        xt = sched.q_sample(x0, t, eps)
        pred = model(xt, t)
        loss = ((pred - eps) ** 2).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
        if step % max(1, cfg.train_steps // 8) == 0:
            losses.append((step, float(loss.item())))
            print(f"train {step:6d}  loss {loss.item():.5f}", flush=True)
    model.eval()
    return losses, time.time() - started


# %%
class VectorMemory:
    """A growing store of (t, x_t, final_x0, mode) from the model's own samples."""

    def __init__(self, cap_per_t: int, tol: int = 12):
        self.cap = cap_per_t
        self.tol = tol
        self.store: dict[int, list[tuple[torch.Tensor, torch.Tensor, int]]] = defaultdict(list)

    def add(self, t: int, x: torch.Tensor, final: torch.Tensor, mode: torch.Tensor) -> None:
        bucket = self.store[int(t)]
        room = self.cap - len(bucket)
        if room <= 0:
            return
        x_cpu = x.detach().cpu()
        final_cpu = final.detach().cpu()
        mode_cpu = mode.detach().cpu()
        for i in range(min(room, x_cpu.shape[0])):
            bucket.append((x_cpu[i].clone(), final_cpu[i].clone(), int(mode_cpu[i])))

    def size(self) -> int:
        return sum(len(v) for v in self.store.values())

    def _key(self, t: int):
        t = int(t)
        if t in self.store:
            return t
        if not self.store:
            return None
        nearest = min(self.store.keys(), key=lambda key: abs(key - t))
        return nearest if abs(nearest - t) <= self.tol else None

    def _stack(self, t: int):
        key = self._key(t)
        if key is None:
            return None
        bucket = self.store[key]
        if not bucket:
            return None
        return torch.stack([entry[0] for entry in bucket])

    def near(self, t: int, x: torch.Tensor):
        mem = self._stack(t)
        if mem is None:
            return None
        d = torch.cdist(x.detach().cpu(), mem)
        return mem[d.argmin(dim=1)].to(x.device)

    def random(self, t: int, n: int):
        mem = self._stack(t)
        if mem is None:
            return None
        idx = torch.randint(0, mem.shape[0], (n,))
        return mem[idx]

    def far(self, t: int, x: torch.Tensor, pool: int = 256):
        mem = self._stack(t)
        if mem is None:
            return None
        if mem.shape[0] > pool:
            idx = torch.randperm(mem.shape[0])[:pool]
            mem = mem[idx]
        d = torch.cdist(x.detach().cpu(), mem)
        return mem[d.argmax(dim=1)].to(x.device)


# %%
def assign_modes(x: torch.Tensor, centers: torch.Tensor):
    d = torch.cdist(x, centers)
    return d.argmin(dim=1), d.min(dim=1).values


def mode_coverage(modes: torch.Tensor, n_modes: int, thresh: float = 0.02):
    counts = torch.bincount(modes, minlength=n_modes).float()
    frac = counts / counts.sum()
    covered = float((frac >= thresh).sum().item()) / n_modes
    entropy = float(-(frac[frac > 0] * frac[frac > 0].log()).sum().item()) / math.log(n_modes)
    return covered, entropy


def precision_recall(gen: torch.Tensor, real: torch.Tensor, k: int = 3):
    d_gr = torch.cdist(gen, real)
    d_rr = torch.cdist(real, real)
    d_rr.fill_diagonal_(float("inf"))
    kk = max(1, min(k, real.shape[0] - 1))
    radius_r = d_rr.kthvalue(kk, dim=1).values
    nearest_r = d_gr.argmin(dim=1)
    precision = float((d_gr.min(dim=1).values <= radius_r[nearest_r]).float().mean().item())

    d_gg = torch.cdist(gen, gen)
    d_gg.fill_diagonal_(float("inf"))
    radius_g = d_gg.kthvalue(max(1, min(kk, gen.shape[0] - 1)), dim=1).values
    d_rg = d_gr.t()
    nearest_g = d_rg.argmin(dim=1)
    recall = float((d_rg.min(dim=1).values <= radius_g[nearest_g]).float().mean().item())
    return precision, recall


def w2_1d(a: torch.Tensor, b: torch.Tensor, q: int = 200) -> float:
    qs = torch.linspace(0.0, 1.0, q)
    aq = torch.quantile(a, qs)
    bq = torch.quantile(b, qs)
    return float(((aq - bq) ** 2).mean().sqrt().item())


def w2_2d(a: torch.Tensor, b: torch.Tensor) -> float:
    return 0.5 * (w2_1d(a[:, 0], b[:, 0]) + w2_1d(a[:, 1], b[:, 1]))


# %%
def ddim_times(T: int, n_steps: int, t_start: int | None = None) -> list[int]:
    start = T - 1 if t_start is None else int(t_start)
    raw = torch.linspace(start, 0, n_steps).round().long().tolist()
    out: list[int] = []
    for t in raw:
        if not out or t != out[-1]:
            out.append(int(t))
    return out


def intervene(x: torch.Tensor, t: int, memory: VectorMemory | None, arm: str, cfg: Config) -> torch.Tensor:
    n = x.shape[0]
    k = max(1, int(cfg.frac * n))
    idx = torch.randperm(n, device=x.device)[:k]

    if arm == "noise":
        return x + cfg.noise_sigma * torch.randn_like(x)
    if arm == "random":
        out = x.clone()
        out[idx] = torch.randn(k, x.shape[1], device=x.device)
        return out
    if memory is None or memory.size() == 0:
        return x

    if arm == "memory_near":
        repl = memory.near(t, x[idx])
    elif arm == "memory_rand":
        repl = memory.random(t, k)
    elif arm == "memory_far":
        repl = memory.far(t, x[idx])
    else:
        return x

    if repl is None:
        return x
    out = x.clone()
    out[idx] = repl.to(x.device)
    return out


# %%
@torch.no_grad()
def sample(
    model: Denoiser,
    sched: Schedule,
    cfg: Config,
    memory: VectorMemory | None = None,
    arm: str = "vanilla",
    x_start: torch.Tensor | None = None,
    t_start: int | None = None,
    record: dict | None = None,
):
    n = cfg.n_particles
    if x_start is None:
        x = torch.randn(n, 2, device=cfg.device)
        t_start = sched.T - 1
    else:
        x = x_start.clone().to(cfg.device)

    times = ddim_times(sched.T, cfg.n_steps, t_start)
    interventions = 0
    traj: list[tuple[int, torch.Tensor]] = []

    for i, t in enumerate(times):
        if record is not None:
            traj.append((int(t), x.clone()))

        if arm != "vanilla" and interventions < cfg.max_interventions:
            frac_i = i / max(1, len(times) - 1)
            if cfg.trigger_min_frac <= frac_i <= cfg.trigger_max_frac:
                spread = float(x.std(dim=0).mean().item())
                if spread < cfg.collapse_threshold:
                    x = intervene(x, t, memory, arm, cfg)
                    interventions += 1

        t_tensor = torch.full((n,), int(t), device=cfg.device, dtype=torch.long)
        eps = model(x, t_tensor)
        ab = sched.abar[t]
        x0 = (x - (1.0 - ab).sqrt() * eps) / ab.sqrt()
        x0 = x0.clamp(-6.0, 6.0)

        if i + 1 < len(times):
            ab_prev = sched.abar[times[i + 1]]
            x = ab_prev.sqrt() * x0 + (1.0 - ab_prev).sqrt() * eps
        else:
            x = x0

    if record is not None:
        final = x
        mode, _ = assign_modes(final, record["centers"])
        for t, xt in traj[:: cfg.mem_stride]:
            record["memory"].add(t, xt, final, mode)

    return x, interventions


# %%
def warmup(model: Denoiser, sched: Schedule, cfg: Config, memory: VectorMemory, centers: torch.Tensor) -> None:
    for _ in range(cfg.warmup_runs):
        sample(
            model,
            sched,
            cfg,
            memory=None,
            arm="vanilla",
            record={"memory": memory, "centers": centers},
        )


# %%
def evaluate_arm(
    model: Denoiser,
    sched: Schedule,
    cfg: Config,
    memory: VectorMemory,
    centers: torch.Tensor,
    real: torch.Tensor,
    arm: str,
    init: str,
    run_idx: int,
):
    gen = torch.Generator(device="cpu")
    gen.manual_seed(cfg.seed * 100_000 + run_idx)

    if init == "prior":
        x_start = torch.randn(cfg.n_particles, 2, generator=gen).to(cfg.device)
        t_start = sched.T - 1
    else:
        t0 = int(cfg.narrow_t_frac * (sched.T - 1))
        base = centers[run_idx % centers.shape[0]].detach().cpu()
        noise = torch.randn(cfg.n_particles, 2, generator=gen)
        x_start = (
            sched.abar[t0].detach().cpu().sqrt() * base
            + cfg.narrow_noise * (1.0 - sched.abar[t0]).detach().cpu().sqrt() * noise
        ).to(cfg.device)
        t_start = t0

    x, n_int = sample(model, sched, cfg, memory=memory, arm=arm, x_start=x_start, t_start=t_start)
    modes, dist = assign_modes(x, centers)
    cov, ent = mode_coverage(modes, cfg.modes)
    precision, recall = precision_recall(x.cpu(), real)
    return {
        "coverage": cov,
        "mode_entropy": ent,
        "quality": float(dist.mean().item()),
        "precision": precision,
        "recall": recall,
        "w2": w2_2d(x.cpu(), real),
        "diversity": float(torch.pdist(x.cpu()).mean().item()),
        "interventions": float(n_int),
    }


# %%
def aggregate(runs: list[dict]) -> dict:
    keys = runs[0].keys()
    out = {}
    for key in keys:
        vals = np.array([r[key] for r in runs], dtype=float)
        out[key] = {
            "mean": float(vals.mean()),
            "std": float(vals.std(ddof=1)) if len(vals) > 1 else 0.0,
        }
    return out


def write_readout(results: dict, cfg: Config) -> None:
    lines = [
        "# MegaHAL dissociation toy",
        "",
        f"Memory entries: {results['memory_size']}",
        f"Train time: {results['train_time_s']:.1f} s",
        "",
        "| init | arm | coverage | entropy | quality | precision | recall | W2 | diversity | interventions |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for init in ("prior", "narrow"):
        for arm, data in results["arms"][init].items():
            a = data["agg"]
            lines.append(
                "| {} | {} | {:.3f} | {:.3f} | {:.3f} | {:.3f} | {:.3f} | {:.3f} | {:.3f} | {:.2f} |".format(
                    init,
                    arm,
                    a["coverage"]["mean"],
                    a["mode_entropy"]["mean"],
                    a["quality"]["mean"],
                    a["precision"]["mean"],
                    a["recall"]["mean"],
                    a["w2"]["mean"],
                    a["diversity"]["mean"],
                    a["interventions"]["mean"],
                )
            )
    lines += [
        "",
        "The null: memory-constrained dissociation must beat `random` on coverage in the",
        "`narrow` regime without worse quality, and must not hurt the `prior` regime.",
        "If it does not, the MegaHAL idea adds nothing over a prior-noise restart here.",
    ]
    with open(os.path.join(cfg.out, "READOUT.md"), "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")


def plot_arms(model, sched, cfg, memory, centers, real) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    arms = ["vanilla", "noise", "random", "memory_near", "memory_rand", "memory_far"]
    fig, axes = plt.subplots(2, 3, figsize=(12, 7))
    for ax, arm in zip(axes.flat, arms):
        gen = torch.Generator(device="cpu")
        gen.manual_seed(12345)
        x_start = torch.randn(cfg.n_particles, 2, generator=gen).to(cfg.device)
        x, _ = sample(model, sched, cfg, memory=memory, arm=arm, x_start=x_start, t_start=sched.T - 1)
        ax.scatter(real[:, 0], real[:, 1], s=2, alpha=0.15, c="gray")
        ax.scatter(x[:, 0].cpu(), x[:, 1].cpu(), s=2, alpha=0.6, c="C0")
        ax.set_title(arm)
        ax.set_aspect("equal")
    fig.tight_layout()
    fig.savefig(os.path.join(cfg.out, "samples.png"), dpi=140)
    plt.close(fig)


# %%
def run_experiment(cfg: Config) -> dict:
    set_seed(cfg.seed)
    if cfg.device == "auto":
        cfg.device = "cuda" if torch.cuda.is_available() else "cpu"
    device = torch.device(cfg.device)
    os.makedirs(cfg.out, exist_ok=True)
    print(f"device={cfg.device} out={cfg.out}", flush=True)

    data, centers, scale = make_data(cfg, device)
    sched = Schedule(cfg.T).to(device)
    model = Denoiser(2, cfg.hidden, cfg.t_dim).to(device)
    losses, train_time = train(model, sched, data, cfg)

    real = data[torch.randperm(data.shape[0])[:2048]].cpu()
    memory = VectorMemory(cfg.mem_cap_per_t)
    warmup(model, sched, cfg, memory, centers)
    print(f"memory entries={memory.size()}", flush=True)

    arms = ["vanilla", "noise", "random", "memory_near", "memory_rand", "memory_far"]
    results = {
        "config": asdict(cfg),
        "scale": scale,
        "memory_size": memory.size(),
        "train_time_s": train_time,
        "losses": losses,
        "arms": {},
    }

    for init in ("prior", "narrow"):
        results["arms"][init] = {}
        for arm in arms:
            runs = [
                evaluate_arm(model, sched, cfg, memory, centers, real, arm, init, r)
                for r in range(cfg.eval_runs)
            ]
            results["arms"][init][arm] = {"agg": aggregate(runs), "runs": runs}
            cov = results["arms"][init][arm]["agg"]["coverage"]["mean"]
            q = results["arms"][init][arm]["agg"]["quality"]["mean"]
            print(f"{init:6s} {arm:12s} coverage={cov:.3f} quality={q:.3f}", flush=True)

    with open(os.path.join(cfg.out, "results.json"), "w", encoding="utf-8") as handle:
        json.dump(results, handle, indent=2)
    write_readout(results, cfg)
    if cfg.plot:
        plot_arms(model, sched, cfg, memory, centers, real)
    print(open(os.path.join(cfg.out, "READOUT.md"), encoding="utf-8").read(), flush=True)
    return results


# %%
def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="tiny run for a local check")
    parser.add_argument("--out", default="out")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--device", default="auto")
    parser.add_argument("--train-steps", type=int, default=None)
    parser.add_argument("--particles", type=int, default=None)
    parser.add_argument("--eval-runs", type=int, default=None)
    parser.add_argument("--warmup-runs", type=int, default=None)
    parser.add_argument("--n-steps", type=int, default=None)
    parser.add_argument("--trigger-min", type=float, default=None)
    parser.add_argument("--trigger-max", type=float, default=None)
    parser.add_argument("--collapse-threshold", type=float, default=None)
    parser.add_argument("--frac", type=float, default=None)
    parser.add_argument("--narrow-t-frac", type=float, default=None)
    parser.add_argument("--narrow-noise", type=float, default=None)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    cfg = Config(out=args.out, seed=args.seed, device=args.device)
    if args.smoke:
        cfg.train_steps = 300
        cfg.n_train = 20_000
        cfg.n_particles = 128
        cfg.n_steps = 20
        cfg.warmup_runs = 2
        cfg.eval_runs = 2
        cfg.mem_cap_per_t = 256
        cfg.plot = False
    for arg_name, attr in (
        ("train_steps", "train_steps"),
        ("particles", "n_particles"),
        ("eval_runs", "eval_runs"),
        ("warmup_runs", "warmup_runs"),
        ("n_steps", "n_steps"),
        ("trigger_min", "trigger_min_frac"),
        ("trigger_max", "trigger_max_frac"),
        ("collapse_threshold", "collapse_threshold"),
        ("frac", "frac"),
        ("narrow_t_frac", "narrow_t_frac"),
        ("narrow_noise", "narrow_noise"),
    ):
        value = getattr(args, arg_name)
        if value is not None:
            setattr(cfg, attr, value)
    run_experiment(cfg)


if __name__ == "__main__":
    main()
