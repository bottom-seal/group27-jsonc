"""ci/build_without_uselocale.sh on the baseline and on a planted rewrite.

The planted one is the mistake 3 of Role B's first 8 attempts made (#23, and
two commits of #26): a helper defined inside #ifdef HAVE_USELOCALE and used
outside it. It passes the gate, which builds with uselocale."""
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "ci" / "build_without_uselocale.sh"


def run(src, out):
    return subprocess.run([str(SCRIPT), str(src), str(out)], capture_output=True, text=True, timeout=600)


def test_baseline_builds(tmp_path):
    result = run(REPO / "json-c", tmp_path / "build")
    assert result.returncode == 0, result.stdout
    assert "BUILDS WITHOUT USELOCALE" in result.stdout


def test_helper_inside_the_ifdef_does_not_build(tmp_path):
    src = tmp_path / "json-c"
    shutil.copytree(REPO / "json-c", src)
    tokener = src / "json_tokener.c"
    text = tokener.read_text(encoding="latin-1")
    anchor = "#ifdef HAVE_USELOCALE\n/* One-time C-numeric locale"
    use = "struct json_tokener *json_tokener_new_ex(int depth)\n{\n"
    assert text.count(anchor) == 1 and text.count(use) == 1
    text = text.replace(anchor, "#ifdef HAVE_USELOCALE\nstatic int json_tokener_helper(void) { return 0; }\n"
                        "/* One-time C-numeric locale")
    text = text.replace(use, use + "\t(void)json_tokener_helper();\n")
    tokener.write_text(text, encoding="latin-1")
    result = run(src, tmp_path / "build")
    assert result.returncode == 1, result.stdout
    assert "json_tokener_helper" in result.stdout
