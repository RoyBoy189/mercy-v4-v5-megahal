"""Turn dissociation_toy.py into a Kaggle notebook.

The .py file is the source of truth. `# %%` markers split it into cells; a
`# %% [markdown]` block becomes a markdown cell. The CLI block is dropped and
replaced with a direct run cell.
"""

import json
import pathlib
import re

HERE = pathlib.Path(__file__).resolve().parent
SRC = HERE / "dissociation_toy.py"
OUT = HERE / "kernel"
OUT.mkdir(exist_ok=True)

source = SRC.read_text(encoding="utf-8")
body = source.split('if __name__ == "__main__":')[0]
parts = re.split(r"^# %% ?(.*)$", body, flags=re.M)

cells = []


def add_code(text: str) -> None:
    text = text.strip("\n")
    if text.strip():
        cells.append(
            {
                "cell_type": "code",
                "execution_count": None,
                "metadata": {},
                "outputs": [],
                "source": text,
            }
        )


def add_markdown(text: str) -> None:
    lines = []
    for line in text.splitlines():
        if line.startswith("# "):
            lines.append(line[2:])
        elif line.startswith("#"):
            lines.append(line[1:])
        else:
            lines.append(line)
    md = "\n".join(lines).strip()
    if md:
        cells.append({"cell_type": "markdown", "metadata": {}, "source": md})


add_code(parts[0])
for i in range(1, len(parts), 2):
    marker = parts[i].strip()
    content = parts[i + 1] if i + 1 < len(parts) else ""
    if marker.startswith("[markdown]"):
        add_markdown(content)
    else:
        add_code(content)

cells.append(
    {
        "cell_type": "code",
        "execution_count": None,
        "metadata": {},
        "outputs": [],
        "source": 'cfg = Config(out="out", device="auto")\nresults = run_experiment(cfg)',
    }
)

notebook = {
    "cells": cells,
    "metadata": {
        "kernelspec": {
            "display_name": "Python 3",
            "language": "python",
            "name": "python3",
        },
        "language_info": {"name": "python"},
    },
    "nbformat": 4,
    "nbformat_minor": 5,
}

(OUT / "notebook.ipynb").write_text(json.dumps(notebook, indent=1), encoding="utf-8")
print(f"wrote {OUT / 'notebook.ipynb'} with {len(cells)} cells")
