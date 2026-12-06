"""The scripted driver (BUILD_SPEC S16; S20.1 and S20.2 row `driver`).

    RunConfig(run_seed, tau, seed_mode, maxlen=40)                      S16.2
    intake_corpus(log, replayer, items) -> None                         S16.6
    scripted_step(log, replayer, entry, cfg, ledger_path) -> dict       S16.3 to S16.5
    run_script(log, replayer, script, cfg, ledger_path) -> list[dict]   S16.2, S16.3

S16.1  Offline only. Nothing here reads standard input, a socket or a prompt, and no
       command-line program wraps the driver: it feeds PRE-WRITTEN lines through the log,
       the walk and the learning rule, so that learn-after-reply and replay can be checked.
S16.2  A script is a list of entries (text, class, session, turn), class partner:human or
       partner:llm.
S16.3  One scripted step, in this order:
         1. append the partner line (learn on_answer for partner:human, never for
            partner:llm) and apply it: the tables do not change;
         2. the partner words by intake; the stream Stream.for_walk(cfg.run_seed, ordinal, 0)
            with ordinal the partner event's place in the log; the walk on the tables;
         3. the rows, X, the whole-line flags, H and the restored text, all on the same
            unchanged tables (ledger.build_record, surface.restore);
         4. append the reply: class self, learn never, answers = the partner line's id, its
            status, text = the restored text, the partner line's session and turn;
         5. apply the reply: it joins `said` and a partner:human line is learned now;
         6. append the record to ledger.jsonl.
       Nothing is appended between steps 1 and 4, so events_before is the reply's ordinal and
       rng.turn == events_before - 1.
S16.4  With status no_voice the steps are the same: the reply has empty text and the
       partner:human line is still learned at step 5.
S16.5  A partner:llm line is logged and answered, never learned (its learn is never).
S16.6  Corpus intake appends each corpus line with learn "now" and applies it; no walk, no
       reply. `items` is a list of (text, class, session, turn, provenance).
S16.8  The driver has no learning code of its own: the tables change only through
       Replayer.apply (S3.10). Own replies are never learned (S1.2, S5.1).
"""

from parta import ledger
from parta import rng
from parta import surface
from parta import walk
from parta.intake import intake
from parta.log import line_id

PARTNER_LEARN = {"partner:human": "on_answer", "partner:llm": "never"}   # S16.3 step 1, S3.7


class RunConfig:
    """The settings of a scripted run (S16.2). Refused values raise ValueError (S18.16)."""

    __slots__ = ("run_seed", "tau", "seed_mode", "maxlen")

    def __init__(self, run_seed, tau, seed_mode, maxlen=40):
        if not isinstance(run_seed, str):
            raise ValueError("run_seed is a string (S11.1): %r" % (run_seed,))
        if seed_mode not in walk.SEED_MODES:
            raise ValueError("seed_mode is input_word or none (S9.8, S18.16): %r" % (seed_mode,))
        self.run_seed = run_seed
        self.tau = walk.dial(tau)                        # S8.2: checked, never reduced
        self.seed_mode = seed_mode
        self.maxlen = walk.guard(maxlen)                 # S10, S18.16

    def __repr__(self):
        return "RunConfig(%r, %r, %r, maxlen=%r)" % (self.run_seed, self.tau, self.seed_mode,
                                                     self.maxlen)


def intake_corpus(log, replayer, items):
    """Append every item to `log` with learn "now" and apply its event to `replayer`."""
    for text, cls, session, turn, provenance in items:
        event = log.append_line(text, cls, session, turn, learn="now", provenance=provenance)
        replayer.apply(event)


def scripted_step(log, replayer, entry, cfg, ledger_path):
    """One scripted step (S16.3) for the pre-written entry (text, class, session, turn).
    Returns the record that was appended to `ledger_path`."""
    text, cls, session, turn = entry
    if cls not in PARTNER_LEARN:
        raise ValueError("a script entry is partner:human or partner:llm (S16.2): %r" % (cls,))
    if not isinstance(cfg, RunConfig):
        raise ValueError("cfg is a RunConfig (S16.2)")
    ordinal = len(log)                                 # the partner event's place (S3.5)
    partner = log.append_line(text, cls, session, turn, learn=PARTNER_LEARN[cls])   # step 1
    replayer.apply(partner)
    tabs = replayer.tables
    stream = rng.Stream.for_walk(cfg.run_seed, ordinal, 0)                          # step 2
    result = walk.walk(tabs, intake(text).words, tau=cfg.tau, seed_mode=cfg.seed_mode,
                       maxlen=cfg.maxlen, chooser=rng.StreamChooser(stream))
    reply_text, fallbacks, from_heard = surface.restore(tabs, result.words, result.cut_fwd,
                                                        result.cut_bwd)            # step 3
    events_before = ordinal + 1
    record = ledger.build_record(
        tabs, result, cfg, reply_id=line_id(events_before), answers=partner.event_id,
        text=reply_text, fallbacks=fallbacks, from_heard=from_heard,
        rng={"run_seed": cfg.run_seed, "turn": ordinal, "walk": 0,
             "key_sha256": stream.key_hex, "draws": stream.draws},
        events_before=events_before)
    reply = log.append_line(reply_text, "self", session, turn, learn="never",
                            answers=partner.event_id, status=result.status)       # step 4
    if reply.event_id != record["reply_id"]:
        raise ValueError("an event was appended between the partner line and its reply "
                         "(S16.3): %s is not %s" % (reply.event_id, record["reply_id"]))
    replayer.apply(reply)                                                           # step 5
    ledger.append_record(ledger_path, record)                                       # step 6
    return record


def run_script(log, replayer, script, cfg, ledger_path):
    """Every entry of `script` as one scripted step, in order. Returns the records."""
    return [scripted_step(log, replayer, entry, cfg, ledger_path) for entry in script]
