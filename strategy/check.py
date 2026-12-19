#!/usr/bin/env python3
"""How well the gate's inputs cover the Test Strategy's equivalence classes
and boundary values (strategy/partitions.py, docs/test-strategy.md).

Usage: python3 strategy/check.py [--inputs FILE]... [--md FILE] [--fail-on-gaps]

For each class: how many inputs fall into it, from which files, and the
shortest one. Classes with no input are listed as gaps. Exit code 0, or 1 with
--fail-on-gaps when some class has no input.
"""
import argparse
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "oracle"))
from partitions import CLASSES, classify  # noqa: E402
from check import load_inputs  # noqa: E402  (oracle/check.py: the gate's own reader)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--inputs", action="append", metavar="FILE",
                    help="input file; repeat for several (default: every oracle/inputs/*.txt)")
    ap.add_argument("--md", help="write the table here as Markdown")
    ap.add_argument("--fail-on-gaps", action="store_true")
    args = ap.parse_args(argv)
    paths = args.inputs or sorted(str(p) for p in (REPO / "oracle" / "inputs").glob("*.txt"))
    lines, source = [], []
    for path in paths:
        got = load_inputs([path])
        lines += got
        source += [Path(path).stem] * len(got)
    hits = classify(lines)

    rows, gaps = [], []
    for c in CLASSES:
        found = hits[c.id]
        files = Counter(source[i] for i in found)
        example = min((lines[i] for i in found), key=len, default="")
        rows.append((c, len(found), files, example))
        if not found:
            gaps.append(c)

    kinds = Counter(c.id.split("-")[0] + ("-" + c.id.split("-")[1][0] if c.id.startswith("EP") else "") for c in CLASSES)
    covered = Counter(c.id.split("-")[0] + ("-" + c.id.split("-")[1][0] if c.id.startswith("EP") else "")
                      for c, n, _, _ in rows if n)
    summary = ", ".join(f"{k} {covered[k]}/{v}" for k, v in sorted(kinds.items()))
    out = [f"{len(lines)} inputs from {len(paths)} files; {len(CLASSES) - len(gaps)} of {len(CLASSES)}"
           f" classes covered ({summary}).", ""]
    out += ["| Id | Area | Class | Inputs | Files | Shortest |", "|---|---|---|---|---|---|"]
    for c, n, files, example in rows:
        shown = example if len(example) <= 40 else example[:37] + "..."
        shown = shown.replace("|", "\\|").replace("`", "'")
        out.append(f"| {c.id} | {c.area} | {c.text.replace('|', '/')} | {n} | "
                   f"{', '.join(f'{f} {k}' for f, k in files.most_common())} | {'`' + shown + '`' if n else '**gap**'} |")
    if gaps:
        out += ["", "Gaps (no input in the class): " + ", ".join(c.id for c in gaps)]
    text = "\n".join(out) + "\n"
    if args.md:
        Path(args.md).write_text(text)
        print(out[0])
        if gaps:
            print(out[-1])
    else:
        print(text)
    return 1 if gaps and args.fail_on_gaps else 0


if __name__ == "__main__":
    sys.exit(main())
