"""Tests for mutate.py, layers.py and report.py (fast: no builds)."""
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / "oracle"))
import layers  # noqa: E402
import mutate  # noqa: E402
import report  # noqa: E402

SNIPPET = """\
#include <stdio.h>
#define LIMIT(a, b) ((a) < (b) ? (a) : (b))
/* a < b && c in a comment */
static int f(int a, int b)
{
	const char *s = "a < b"; // a == b
	char q = '<';
	int n = 0;
	if (a < b && !q)
		n = a + 1;
	n++;
	return n;
}
"""


def mutants_of(text):
    return [(m["operator"], text[m["start"]:m["end"]], m["replacement"], m["line"]) for m in mutate.make_mutants(text)]


def test_only_code_is_mutated():
    found = mutants_of(SNIPPET)
    lines = {line for *_, line in found}
    assert lines <= {8, 9, 10, 11, 12}  # not the #define, the comment, or the string and char lines
    assert ("ROR", "<", "<=", 9) in found
    assert ("LCR", "&&", "||", 9) in found
    assert ("UOD", "!", "", 9) in found
    assert ("AOR", "+", "-", 10) in found
    assert ("AOR", "++", "--", 11) in found
    assert ("CRP", "1", "0", 10) in found
    assert ("SDL", "return n;", ";", 12) in found
    assert ("SDL", "n = a + 1;", ";", 10) in found


def test_declarations_and_signs_are_left_alone():
    found = mutants_of(SNIPPET)
    assert not any(op == "SDL" and line == 8 for op, _, _, line in found)  # int n = 0; is a declaration
    text = "static int g(int a)\n{\n\treturn -a + -1;\n}\n"
    aor = [(orig, line) for op, orig, _, line in mutants_of(text) if op == "AOR"]
    assert aor == [("+", 3)]  # the unary minus signs are not arithmetic


def test_every_mutant_keeps_the_line_numbers():
    for m in mutate.make_mutants(SNIPPET):
        assert mutate.apply(SNIPPET, m).count("\n") == SNIPPET.count("\n")


def test_hex_constants_stay_hex():
    text = "static int h(int c)\n{\n\treturn c & 0xe0;\n}\n"
    assert ("CRP", "0xe0", "0xe1", 3) in mutants_of(text)


def test_sample_is_reproducible_and_proportional():
    ms = mutate.make_mutants(SNIPPET * 1)
    ms = [dict(m, id=i) for i, m in enumerate(ms * 20, 1)]
    a, b = mutate.sample(ms, 30, 1), mutate.sample(ms, 30, 1)
    assert a == b and len(a) == 30
    share = Counter(m["operator"] for m in a)
    total = Counter(m["operator"] for m in ms)
    for op in total:
        assert abs(share[op] - 30 * total[op] / len(ms)) <= 1


def test_baseline_states_are_found():
    from check import baseline_tokener_source
    text = baseline_tokener_source().decode("latin-1")
    states = mutate.parse_ex_states(text)
    lines = text.split("\n")
    null_case = next(i for i, line in enumerate(lines, 1) if "case json_tokener_state_null:" in line)
    out_label = next(i for i, line in enumerate(lines, 1) if line.startswith("out:"))
    assert states[null_case + 3] == "null"
    assert states[out_label + 1] == "(out)"
    assert len({v for v in states.values() if not v.startswith("(")}) == 27  # every state of the tokener


@pytest.mark.parametrize("way,expected", [
    ("oneshot/strict", "one-call"), ("noterm/utf8", "one-call"), ("parse", "one-call"), ("depth64", "one-call"),
    ("api/len=-2", "one-call"), ("api/error_desc(3)", "one-call"),
    ("reuse/default", "reset"), ("afterreset/next", "reset"),
    ("bytewise/strict", "pieces"), ("bytewise-depth5-calls/default", "pieces"), ("split12/utf8", "pieces"),
    ("stream3/trailing", "documents"), ("turns-with-next/strict", "documents"), ("two/strict-depth5", "documents"),
    ("oom3/default", "memory"), ("oomb12/default", "memory"), ("oomv7/default", "memory"),
    ("api/oomnew2/depth5", "memory"), ("de_DE/strict", "locale"), ("de_DE-restored/default", "locale"),
])
def test_ways_are_grouped_into_layers(way, expected):
    assert layers.layer(way) == expected


def test_flag_sets():
    assert layers.flag_set("oneshot/strict+trailing+utf8") == "strict+trailing+utf8"
    assert layers.flag_set("parse") == "default"
    assert layers.flag_set("two/strict-depth5") == "default"


def test_report_counts_only_what_compiles_and_differs():
    entries = [
        {"name": "a", "status": "killed", "layers": {"one-call": 3, "pieces": 1}, "files": {"core": 4}, "flags": {"default": 4}},
        {"name": "b", "status": "killed", "layers": {"pieces": 2}, "files": {"core": 2}, "flags": {"strict": 2}},
        {"name": "c", "status": "crash", "events": ["crash"], "crash_file": "large"},
        {"name": "d", "status": "survived"},
        {"name": "e", "status": "werror"},
        {"name": "f", "status": "equivalent"},
    ]
    s = report.summarize(entries)
    assert s["score"]["caught"] == 3 and s["score"]["judged"] == 4
    assert s["score_with_werror"]["caught"] == 4
    assert s["layers"]["pieces"] == {"detects": 2, "only": 1}
    assert s["layers"]["crash"] == {"detects": 1, "only": 1}
    assert s["files"]["large"] == {"detects": 1, "only": 1}
    assert s["killed_only_with_flags"] == 1
    assert s["cumulative"][0] == {"layers": ["one-call"], "added": "one-call", "caught": 2, "score": 0.5}
    assert s["cumulative"][-1]["caught"] == 3
    json.dumps(s)  # serializable
    assert "75.0%" in report.render(s)


def test_wilson_interval():
    low, high = report.wilson(90, 100)
    assert 0.82 < low < 0.83 and 0.94 < high < 0.95
    assert report.wilson(0, 0) == (0.0, 0.0)
