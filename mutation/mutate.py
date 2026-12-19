#!/usr/bin/env python3
"""Make mutants of json_tokener.c: copies with one small deliberate mistake.

Usage: python3 mutation/mutate.py [SOURCE] --out DIR [--sample N] [--seed S]
       (SOURCE defaults to the baseline json_tokener.c pinned in oracle/check.py)

Each mutant changes one token, or deletes one statement, in C code. Comments,
string and character literals and preprocessor lines are never touched, and
every mutant keeps the original's line numbers. Operators (Offutt et al.'s
selective set, plus C-specific statement deletion):

  ROR  relational:  ==  <-> !=,  <  -> <=,  <= -> <,  >  -> >=,  >= -> >
  LCR  logical:     &&  <-> ||
  AOR  arithmetic:  +   <-> -  (binary),  ++ <-> --
  UOD  delete a logical !
  CRP  constant:    0 -> 1, 1 -> 0, n -> n+1 (integer literals)
  SDL  delete one statement: break; continue; goto ...; return ...;,
       an assignment, or a call (the line keeps its other text)

Writes DIR/mutants.json (one entry per mutant: id, operator, line, function,
the line before and after) and DIR/m<id>.c. With --sample, keeps N mutants
drawn at random with --seed, in proportion to how many each operator makes;
the full list stays reproducible from the same source and seed.
"""
import argparse
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "oracle"))

# One C token, or a stretch to skip. Order matters: comments and literals
# first, so nothing inside them is ever seen as code.
LEXER = re.compile(r"""
    (?P<comment>/\*.*?\*/|//[^\n]*)
  | (?P<string>"(?:[^"\\\n]|\\.)*")
  | (?P<char>'(?:[^'\\\n]|\\.)*')
  | (?P<number>\b(?:0[xX][0-9A-Fa-f]+|\d+)(?P<suffix>[uUlL]*)\b(?!\.))
  | (?P<ident>[A-Za-z_]\w*)
  | (?P<op>\+\+|--|&&|\|\||==|!=|<=|>=|->|<<=|>>=|<<|>>|[-+*/%&|^]=|[-+*/%<>=!&|^~?:;,.(){}\[\]])
  | (?P<space>\s+)
  | (?P<other>.)
""", re.S | re.X)

ROR = {"==": ["!="], "!=": ["=="], "<": ["<="], "<=": ["<"], ">": [">="], ">=": [">"]}
LCR = {"&&": ["||"], "||": ["&&"]}
AOR = {"+": ["-"], "-": ["+"], "++": ["--"], "--": ["++"]}
# A + or - after one of these is unary (a sign), not arithmetic.
UNARY_AFTER = {None, "(", "[", ",", "=", "return", "?", ":", "==", "!=", "<", ">", "<=", ">=",
               "&&", "||", "!", "+", "-", "*", "/", "%", "+=", "-=", "*=", "/=", "case", "{", ";"}
SIMPLE_STATEMENT = re.compile(r"""
    ^(?P<indent>[ \t]*)
    (?P<stmt>
        break\s*;
      | continue\s*;
      | goto\s+\w+\s*;
      | return\b[^;{}]*;
      | (?:\*\s*)?[A-Za-z_][\w.\->\[\]]*(?:\s*\[[^\]]*\])*\s*(?:[-+*/|&]?=)(?!=)[^;{}]*;   # assignment
      | [A-Za-z_]\w*\s*\([^;{}]*\)\s*;                                                    # call
    )""", re.X)


def preprocessor_lines(text: str) -> set:
    """1-based numbers of lines that belong to a preprocessor directive,
    including continuation lines and macro bodies."""
    lines, inside = set(), False
    for number, line in enumerate(text.split("\n"), 1):
        if inside or line.lstrip().startswith("#"):
            lines.add(number)
            inside = line.rstrip().endswith("\\")
    return lines


def tokens(text: str):
    """(kind, value, start offset, line) for every code token."""
    line = 1
    for m in LEXER.finditer(text):
        kind = m.lastgroup if m.lastgroup != "suffix" else "number"
        value = m.group(kind)
        if kind not in ("space", "comment", "other"):
            yield kind, value, m.start(kind), line
        line += m.group(0).count("\n")


def functions(text: str) -> dict:
    """Line number -> name of the function whose body it is in (top-level
    braces only). Lines outside any function map to nothing."""
    owner, depth, name, pending, current = {}, 0, None, None, None
    for kind, value, _start, line in tokens(text):
        if depth == 0:
            if kind == "ident":
                pending = value if pending != "=" else pending
            if value == "(" and pending not in (None, "="):
                name = pending
            if value == "=":
                pending, name = "=", None
            if value == ";":
                pending, name = None, None
        if value == "{":
            if depth == 0:
                current = name
            depth += 1
        elif value == "}":
            depth -= 1
            if depth == 0:
                current, name, pending = None, None, None
        if current:
            owner[line] = current
    # Fill the blank and comment-only lines inside each body.
    lines = sorted(owner)
    for a, b in zip(lines, lines[1:]):
        if owner[a] == owner[b]:
            for line in range(a + 1, b):
                owner[line] = owner[a]
    return owner


def parse_ex_states(text: str) -> dict:
    """Line number -> where in json_tokener_parse_ex it is: the
    `case json_tokener_state_...:` region of the big switch, "(setup)"
    before the switch, "(loop)" after it and "(out)" from the out: label."""
    owner = functions(text)
    region = {}
    switch_start = switch_end = None
    depth = 0
    seen_switch = False
    for kind, value, _start, line in tokens(text):
        if owner.get(line) != "json_tokener_parse_ex":
            continue
        if value == "switch" and switch_start is None:
            seen_switch = True
        elif value == "{" and seen_switch:
            if switch_start is None:
                switch_start, depth = line, 0
            depth += 1
        elif value == "}" and switch_start is not None and switch_end is None:
            depth -= 1
            if depth == 0:
                switch_end = line
    state = "(setup)"
    for number, line in enumerate(text.split("\n"), 1):
        if owner.get(number) != "json_tokener_parse_ex":
            continue
        m = re.match(r"\s*case\s+json_tokener_state_(\w+)\s*:", line)
        if m and switch_start and switch_start < number < switch_end:
            state = m.group(1)
        if switch_end and number > switch_end:
            state = "(out)" if re.match(r"\s*out:", line) or state == "(out)" else "(loop)"
        region[number] = state
    return region


def make_mutants(text: str) -> list:
    """Every mutant of text, in a fixed order: dicts with operator, line,
    function, start, end (offsets of the replaced text) and replacement."""
    skip = preprocessor_lines(text)
    owner = functions(text)
    out = []
    previous = None
    for kind, value, start, line in tokens(text):
        if line in skip or line not in owner:
            previous = value
            continue
        end = start + len(value)
        options = []
        if kind == "op":
            if value in ROR:
                options += [("ROR", r) for r in ROR[value]]
            if value in LCR:
                options += [("LCR", r) for r in LCR[value]]
            if value in ("+", "-") and previous not in UNARY_AFTER:
                options += [("AOR", r) for r in AOR[value]]
            if value in ("++", "--"):
                options += [("AOR", r) for r in AOR[value]]
            if value == "!":
                options.append(("UOD", ""))
        elif kind == "number":
            digits = re.match(r"(0[xX][0-9A-Fa-f]+|\d+)(.*)", value)
            n, suffix = int(digits.group(1), 0), digits.group(2)
            if n == 0:
                options.append(("CRP", "1" + suffix))
            elif n == 1:
                options.append(("CRP", "0" + suffix))
            else:
                bigger = hex(n + 1) if digits.group(1).lower().startswith("0x") else str(n + 1)
                options.append(("CRP", bigger + suffix))
        for operator, replacement in options:
            out.append({"operator": operator, "line": line, "function": owner[line],
                        "start": start, "end": end, "replacement": replacement})
        previous = value
    # Statement deletion: one simple statement at the start of a line.
    offset = 0
    for number, line_text in enumerate(text.split("\n"), 1):
        if number not in skip and number in owner:
            m = SIMPLE_STATEMENT.match(line_text)
            # Keep declarations ("int x = 0;") and case labels.
            if m and not re.match(r"\s*(?:const\s+|static\s+|struct\s+|unsigned\s+|enum\s+)*"
                                  r"(?:int|char|double|size_t|long|json_bool|[a-z_]+_t)\b\s*\**\s*\w+\s*=",
                                  line_text):
                s = offset + m.start("stmt")
                out.append({"operator": "SDL", "line": number, "function": owner[number],
                            "start": s, "end": offset + m.end("stmt"), "replacement": ";"})
        offset += len(line_text) + 1
    out.sort(key=lambda m: (m["start"], m["operator"], m["replacement"]))
    return out


def apply(text: str, mutant: dict) -> str:
    return text[:mutant["start"]] + mutant["replacement"] + text[mutant["end"]:]


def sample(mutants: list, n: int, seed: int) -> list:
    """n mutants drawn at random, each operator in proportion to its share
    (largest remainder), in source order."""
    if n >= len(mutants):
        return list(mutants)
    rng = random.Random(seed)
    groups = defaultdict(list)
    for m in mutants:
        groups[m["operator"]].append(m)
    quota = {op: n * len(ms) / len(mutants) for op, ms in groups.items()}
    take = {op: int(q) for op, q in quota.items()}
    for op in sorted(quota, key=lambda op: quota[op] - take[op], reverse=True)[:n - sum(take.values())]:
        take[op] += 1
    chosen = [m for op in sorted(groups) for m in rng.sample(groups[op], take[op])]
    return sorted(chosen, key=lambda m: m["id"])


def describe(text: str, mutant: dict) -> dict:
    lines = text.split("\n")
    after = apply(text, mutant).split("\n")
    return {**mutant, "before": lines[mutant["line"] - 1].strip(), "after": after[mutant["line"] - 1].strip()}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", nargs="?", help="json_tokener.c to mutate (default: the pinned baseline)")
    ap.add_argument("--out", required=True, help="folder for the mutants")
    ap.add_argument("--sample", type=int, help="keep this many, drawn at random per operator")
    ap.add_argument("--seed", type=int, default=27)
    args = ap.parse_args(argv)
    if args.source:
        text = Path(args.source).read_bytes().decode("latin-1")
    else:
        from check import baseline_tokener_source
        text = baseline_tokener_source().decode("latin-1")
    mutants = make_mutants(text)
    for number, m in enumerate(mutants, 1):
        m["id"] = number
    chosen = sample(mutants, args.sample, args.seed) if args.sample else mutants
    states = parse_ex_states(text)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    entries = []
    for m in chosen:
        (out / f"m{m['id']:04d}.c").write_bytes(apply(text, m).encode("latin-1"))
        entries.append({**describe(text, m), "state": states.get(m["line"])})
    (out / "original.c").write_bytes(text.encode("latin-1"))
    (out / "mutants.json").write_text(json.dumps({"made": len(mutants), "seed": args.seed,
                                                  "sample": args.sample, "mutants": entries}, indent=1))
    counts = Counter(m["operator"] for m in chosen)
    print(f"{len(mutants)} mutants made, {len(chosen)} written to {out}: "
          + ", ".join(f"{op} {n}" for op, n in sorted(counts.items())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
