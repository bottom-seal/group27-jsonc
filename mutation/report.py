#!/usr/bin/env python3
"""Summarize mutation results: the gate's mutation score, and which of its
layers and input files catch what.

Usage: python3 mutation/report.py DIR [--md FILE] [--json FILE]

DIR holds results.jsonl from run.py. Prints a Markdown report (or writes it
to --md) and can write the numbers to --json.

The score counts only mutants that compile and are not equivalent:

    score = caught / (caught + survived)

where caught = killed (an answer differs) + crash + timeout. Mutants that
json-c's -Werror build rejects ("werror") are reported separately and left
out, so the score measures what the gate's answers and sanitizers catch.
The 95% interval is Wilson's, which matters when a sample was run.
"""
import argparse
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from layers import EVENTS, FLAG_SETS, LAYER_NAMES, LAYERS  # noqa: E402

CAUGHT = ("killed", "crash", "timeout")
JUDGED = CAUGHT + ("survived",)
STATUS_ORDER = ("killed", "crash", "timeout", "survived", "werror", "unviable", "equivalent", "duplicate")


def load(folder: Path) -> list:
    path = folder / "results.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def wilson(k: int, n: int, z: float = 1.96) -> tuple:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    centre = (p + z * z / (2 * n)) / (1 + z * z / n)
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return (max(0.0, centre - half), min(1.0, centre + half))


def score(entries: list) -> dict:
    caught = sum(e["status"] in CAUGHT for e in entries)
    judged = sum(e["status"] in JUDGED for e in entries)
    low, high = wilson(caught, judged)
    return {"caught": caught, "judged": judged, "score": caught / judged if judged else None,
            "ci95": [round(low, 4), round(high, 4)]}


def pct(x) -> str:
    return "-" if x is None else f"{100 * x:.1f}%"


def detected_by(entry: dict) -> set:
    """Gate layers that saw a difference, plus crash/timeout/output events."""
    return set(entry.get("layers", {})) | set(entry.get("events", []))


def summarize(entries: list) -> dict:
    mutants = [e for e in entries if not e.get("candidate")]
    statuses = Counter(e["status"] for e in mutants)
    caught = [e for e in mutants if e["status"] in CAUGHT]
    judged = [e for e in mutants if e["status"] in JUDGED]

    by_layer = {}
    for name in LAYER_NAMES + list(EVENTS):
        hits = [e for e in caught if name in detected_by(e)]
        only = [e for e in hits if detected_by(e) == {name}]
        by_layer[name] = {"detects": len(hits), "only": len(only)}

    # Add the layers one at a time, in the order the gate grew: what share of
    # the judged mutants would a gate with only these layers (plus the
    # sanitizers, which watch every layer) have caught?
    cumulative, have = [], set(EVENTS)
    for name in LAYER_NAMES[::-1]:  # one-call first, memory last
        have.add(name)
        k = sum(bool(detected_by(e) & have) for e in caught)
        cumulative.append({"layers": sorted(have - set(EVENTS)), "added": name, "caught": k,
                           "score": k / len(judged) if judged else None})

    files = defaultdict(lambda: {"detects": 0, "only": 0})
    for e in caught:
        seen = set(e.get("files", {}))
        if e["status"] in ("crash", "timeout") and e.get("crash_file"):
            seen.add(e["crash_file"])
        for f in seen:
            files[f]["detects"] += 1
            if len(seen) == 1:
                files[f]["only"] += 1

    killed = [e for e in mutants if e["status"] == "killed"]
    non_default = [e for e in killed if e.get("flags") and set(e["flags"]) <= set(FLAG_SETS) - {"default"}]

    def grouped(key):
        out = {}
        for value in sorted({str(e.get(key)) for e in mutants}):
            group = [e for e in mutants if str(e.get(key)) == value]
            out[value] = {"made": len(group), **score(group),
                          "werror": sum(e["status"] == "werror" for e in group)}
        return out

    parse_ex = [e for e in mutants if e.get("function") == "json_tokener_parse_ex"]
    states = {}
    for value in sorted({e.get("state") for e in parse_ex if e.get("state")}):
        states[value] = score([e for e in parse_ex if e.get("state") == value])

    survivors = sorted((e for e in mutants if e["status"] == "survived"), key=lambda e: e.get("line", 0))
    return {
        "mutants": len(mutants), "statuses": {s: statuses.get(s, 0) for s in STATUS_ORDER},
        "score": score(mutants),
        "score_with_werror": score([{**e, "status": "killed" if e["status"] == "werror" else e["status"]}
                                    for e in mutants]),
        "layers": by_layer, "cumulative": cumulative, "files": dict(files),
        "killed_only_with_flags": len(non_default), "killed": len(killed),
        "operators": grouped("operator"), "functions": grouped("function"), "states": states,
        "survivors": [{k: e.get(k) for k in ("name", "operator", "line", "function", "state", "before", "after")}
                      for e in survivors],
        "candidates": [e for e in entries if e.get("candidate")],
    }


def render(s: dict) -> str:
    st, sc = s["statuses"], s["score"]
    lines = ["# Mutation testing of the gate", ""]
    lines += [f"{s['mutants']} mutants of the baseline `json_tokener.c`.", "",
              "| Status | Count | Meaning |", "|---|---|---|"]
    meaning = {"killed": "an answer differs from the baseline's", "crash": "crash or sanitizer report",
               "timeout": "past the gate's time limit", "survived": "the gate passes it",
               "werror": "json-c's `-Werror` build rejects a new warning",
               "unviable": "does not compile", "equivalent": "same machine code as the original (-O2)",
               "duplicate": "same machine code as an earlier mutant"}
    lines += [f"| {k} | {v} | {meaning[k]} |" for k, v in st.items()]
    lines += ["", f"**Mutation score: {pct(sc['score'])}** ({sc['caught']} of {sc['judged']} mutants that compile "
              f"and are not equivalent; 95% CI {pct(sc['ci95'][0])} to {pct(sc['ci95'][1])}). "
              f"Counting the `-Werror` rejections as caught: {pct(s['score_with_werror']['score'])}.", ""]

    lines += ["## Which layer of the gate catches them", "",
              "Of the caught mutants, how many each layer sees, and how many only that layer sees.", "",
              "| Layer | What it adds | Detects | Only this one |", "|---|---|---|---|"]
    about = {name: text for name, text, _ in LAYERS} | EVENTS
    for name, v in s["layers"].items():
        lines.append(f"| {name} | {about[name]} | {v['detects']} | {v['only']} |")
    lines += ["", "Adding the layers one at a time (the sanitizers and time limit always on):", "",
              "| Gate with | Caught | Score |", "|---|---|---|"]
    for c in s["cumulative"]:
        lines.append(f"| + {c['added']} | {c['caught']} | {pct(c['score'])} |")
    lines += ["", f"{s['killed_only_with_flags']} of {s['killed']} killed mutants show only under a non-default"
              " flag set (STRICT, VALIDATE_UTF8, ALLOW_TRAILING_CHARS).", ""]

    lines += ["## Which input file catches them", "", "| Input file | Detects | Only this one |", "|---|---|---|"]
    for name, v in sorted(s["files"].items(), key=lambda kv: -kv[1]["detects"]):
        lines.append(f"| {name} | {v['detects']} | {v['only']} |")

    lines += ["", "## By operator", "", "| Operator | Made | -Werror | Judged | Caught | Score |", "|---|---|---|---|---|---|"]
    for op, v in s["operators"].items():
        lines.append(f"| {op} | {v['made']} | {v['werror']} | {v['judged']} | {v['caught']} | {pct(v['score'])} |")
    lines += ["", "## By function", "", "| Function | Made | Judged | Score |", "|---|---|---|---|"]
    for fn, v in sorted(s["functions"].items(), key=lambda kv: -kv[1]["made"]):
        lines.append(f"| `{fn}` | {v['made']} | {v['judged']} | {pct(v['score'])} |")
    lines += ["", "## `json_tokener_parse_ex` by state (weakest first)", "",
              "| State | Judged | Survived | Score |", "|---|---|---|---|"]
    for name, v in sorted(s["states"].items(), key=lambda kv: (kv[1]["score"] if kv[1]["score"] is not None else 2,
                                                               -kv[1]["judged"])):
        if v["judged"]:
            lines.append(f"| {name} | {v['judged']} | {v['judged'] - v['caught']} | {pct(v['score'])} |")

    lines += ["", f"## Survivors ({len(s['survivors'])})", "", "| Mutant | Line | Where | Before | After |",
              "|---|---|---|---|---|"]
    for e in s["survivors"]:
        where = e["state"] or e["function"]
        lines.append(f"| {e['name']} ({e['operator']}) | {e['line']} | {where} | `{e['before']}` | `{e['after']}` |")
    if s["candidates"]:
        lines += ["", "## Other versions", "", "| Version | Status | Layers | Example |", "|---|---|---|---|"]
        for e in s["candidates"]:
            ex = e.get("example", {})
            lines.append(f"| {e['name']} | {e['status']} | {', '.join(sorted(detected_by(e))) or '-'} | "
                         f"{ex.get('way', e.get('detail', ''))} |")
    return "\n".join(lines).replace("``", "` `") + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder")
    ap.add_argument("--md", help="write the Markdown report here instead of printing it")
    ap.add_argument("--json", help="also write the numbers here")
    args = ap.parse_args(argv)
    s = summarize(load(Path(args.folder)))
    text = render(s)
    if args.md:
        Path(args.md).write_text(text)
    else:
        print(text)
    if args.json:
        Path(args.json).write_text(json.dumps(s, indent=1, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
