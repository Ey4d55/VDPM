"""Build the revised manuscript and the response to the reviewer as Word files.

Usage::

    python paper/build.py

Steps:

1. Fill every ``{{key}}`` placeholder from ``paper/values.json`` (written by
   ``paper/values.py`` from the archived results). The build stops if any
   placeholder is left unfilled.
2. Number figures and tables in order of appearance. A figure is declared by an
   image with the attribute ``{#fig:label}``; a table by a caption line that
   starts with ``Table {tbl:label}.``. Every ``{fig:label}`` and ``{tbl:label}``
   in the text is replaced by its number.
3. Convert to ``.docx`` with pandoc (citations: ``references.bib`` and the numeric
   CSL style; equations become native Word equations), then apply the page, font and
   table styling of ``paper/docx_style.py`` when ``python-docx`` is installed.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

PAPER = Path(__file__).resolve().parent
sys.path.insert(0, str(PAPER))
try:  # optional Word styling (python-docx)
    import docx_style as style
except ImportError:  # pragma: no cover - build still works with pandoc's defaults
    style = None
ROOT = PAPER.parent
OUT = PAPER / "build"
RESOURCES = [PAPER, ROOT / "results" / "revision", ROOT / "results" / "cfd", ROOT / "results"]

PLACEHOLDER = re.compile(r"\{\{([a-z0-9_]+)\}\}")
FIG_DECL = re.compile(r"^!\[(.*)\]\(([^)]+)\)\{#fig:([a-z0-9_-]+)([^}]*)\}\s*$", re.M)
TBL_DECL = re.compile(r"^Table \{tbl:([a-z0-9_-]+)\}\.", re.M)
REF = re.compile(r"\{(fig|tbl):([a-z0-9_-]+)\}")
# pandoc drops \tag{} when it writes Word equations, so the number is written into the equation
TAG = re.compile(r"\s*\\tag\{([^}]*)\}\s*\$\$")


def fill(text: str, values: dict[str, str], name: str) -> str:
    missing = sorted({k for k in PLACEHOLDER.findall(text) if k not in values})
    if missing:
        sys.exit(f"{name}: no value for placeholder(s) {', '.join(missing)}")
    text = PLACEHOLDER.sub(lambda m: str(values[m.group(1)]), text)
    return TAG.sub(lambda m: rf" \qquad\qquad ({m.group(1)})$$", text)


def number(text: str, numbers: dict[str, dict[str, int]] | None = None) -> tuple[str, dict]:
    """Number figures and tables of a document, or reuse the numbers of another one."""
    if numbers is None:
        figs: dict[str, int] = {}
        for m in FIG_DECL.finditer(text):
            if m.group(3) in figs:
                sys.exit(f"figure label declared twice: {m.group(3)}")
            figs[m.group(3)] = len(figs) + 1
        tbls: dict[str, int] = {}
        for m in TBL_DECL.finditer(text):
            if m.group(1) in tbls:
                sys.exit(f"table label declared twice: {m.group(1)}")
            tbls[m.group(1)] = len(tbls) + 1
        numbers = {"fig": figs, "tbl": tbls}
    else:
        figs, tbls = numbers["fig"], numbers["tbl"]

    def caption(m: re.Match[str]) -> str:
        n = figs[m.group(3)]
        return f"![Figure {n}. {m.group(1)}]({m.group(2)}){{#fig:{m.group(3)}{m.group(4)}}}"

    text = FIG_DECL.sub(caption, text)

    def ref(m: re.Match[str]) -> str:
        table = numbers[m.group(1)]
        if m.group(2) not in table:
            sys.exit(f"undefined reference {{{m.group(1)}:{m.group(2)}}}")
        return str(table[m.group(2)])

    return REF.sub(ref, text), numbers


def pandoc(src: Path, dst: Path) -> None:
    cmd = [
        "pandoc",
        str(src),
        "--from=markdown+tex_math_dollars+pipe_tables+implicit_figures",
        "--citeproc",
        f"--bibliography={PAPER / 'references.bib'}",
        f"--csl={PAPER / 'numeric.csl'}",
        "--resource-path=" + ":".join(str(p) for p in RESOURCES),
        "-o",
        str(dst),
    ]
    ref = PAPER / "reference.docx"
    if style is not None and not ref.exists():
        style.make_reference(ref)
    if ref.exists():
        cmd.insert(2, f"--reference-doc={ref}")
    subprocess.run(cmd, check=True)
    if style is not None:
        style.finish(dst)


def main() -> None:
    values = json.loads((PAPER / "values.json").read_text(encoding="utf8"))
    OUT.mkdir(exist_ok=True)
    ms, numbers = number(fill((PAPER / "manuscript.md").read_text("utf8"), values, "manuscript"))
    (OUT / "manuscript.md").write_text(ms, encoding="utf8")
    resp_values = {**values, **{f"fig_{k}": str(v) for k, v in numbers["fig"].items()}}
    resp_values.update({f"tab_{k}": str(v) for k, v in numbers["tbl"].items()})
    rs, _ = number(
        fill((PAPER / "response.md").read_text("utf8"), resp_values, "response"), numbers
    )
    (OUT / "response.md").write_text(rs, encoding="utf8")
    pandoc(OUT / "manuscript.md", OUT / "VDPM_revised_manuscript.docx")
    pandoc(OUT / "response.md", OUT / "VDPM_response_to_reviewer.docx")
    print(json.dumps(numbers, indent=1))


if __name__ == "__main__":
    main()
