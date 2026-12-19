"""run.py end to end on planted versions of the baseline (about a minute)."""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MUTATION = HERE.parent
REPO = MUTATION.parent
sys.path.insert(0, str(REPO / "oracle"))
from check import baseline_tokener_source  # noqa: E402

BASE = baseline_tokener_source().decode("latin-1")
COMMENT_COPY = "\t\t\tprintbuf_memappend_checked(tok->pb, case_start, 1 + str - case_start);\n" \
               "\t\t\tstate = json_tokener_state_comment_end;"


def plant(old: str, new: str) -> str:
    assert BASE.count(old) == 1, old
    return BASE.replace(old, new)


PLANTED = {
    # Only a comment changes: same machine code as the original.
    "m0001": ("equivalent", plant("/* aka starts with 'n' */", "/* starts with n */")),
    # An object end accepted for any later character (~, DEL): an answer differs.
    "m0002": ("killed", plant("\t\tcase json_tokener_state_object_field_start_after_sep:\n\t\t\tif (c == '}')",
                              "\t\tcase json_tokener_state_object_field_start_after_sep:\n\t\t\tif (c >= '}')")),
    # Comment text is copied into tok->pb but never read: no answer changes.
    "m0003": ("survived", plant(COMMENT_COPY, "\t\t\t;\n\t\t\tstate = json_tokener_state_comment_end;")),
    # A syntax error.
    "m0004": ("unviable", plant("static int json_tokener_parse_double(const char *buf, int len, double *retval)\n{", "static int json_tokener_parse_double(const char *buf, int len, double *retval)\n{{")),
    # A missing break falls through: json-c's -Werror build rejects it.
    "m0005": ("werror", plant("\t\t\tstate = json_tokener_state_escape_unicode_need_u;\n\t\t\tbreak;",
                              "\t\t\tstate = json_tokener_state_escape_unicode_need_u;\n\t\t\t;")),
}


def test_statuses_and_report(tmp_path):
    entries = []
    for name, (expected, text) in PLANTED.items():
        (tmp_path / f"{name}.c").write_text(text, encoding="latin-1")
        entries.append({"id": int(name[1:]), "operator": "X", "line": 1, "function": "f", "state": None,
                        "before": "", "after": "", "start": 0, "end": 0, "replacement": ""})
    (tmp_path / "mutants.json").write_text(json.dumps({"made": len(entries), "mutants": entries}))
    run = subprocess.run([sys.executable, str(MUTATION / "run.py"), str(tmp_path), "--jobs", "2", "--slowdown", "5",
                          "--build-dir", str(REPO / ".build" / "oracle")], capture_output=True, text=True, timeout=900)
    assert run.returncode == 0, run.stdout + run.stderr
    got = {json.loads(line)["name"]: json.loads(line) for line in (tmp_path / "results.jsonl").read_text().splitlines()}
    for name, (expected, _) in PLANTED.items():
        assert got[name]["status"] == expected, (name, got[name])
    assert got["m0002"]["layers"] and got["m0002"]["example"]["way"]

    # A rerun finds every result in place and runs nothing.
    again = subprocess.run([sys.executable, str(MUTATION / "run.py"), str(tmp_path), "--jobs", "2"],
                           capture_output=True, text=True, timeout=600)
    assert again.returncode == 0 and "[" not in again.stdout.split("\n", 1)[1]

    md = tmp_path / "results.md"
    subprocess.run([sys.executable, str(MUTATION / "report.py"), str(tmp_path), "--md", str(md)], check=True)
    text = md.read_text()
    assert "Mutation score: 50.0%" in text  # killed 1 of killed + survived 2
    assert "| m0003 (X) |" in text
