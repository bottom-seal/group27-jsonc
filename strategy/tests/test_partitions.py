"""Every class in partitions.py has an input it must accept and one it must
not, so a class that matches everything (or nothing) is caught here."""
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
STRATEGY = HERE.parent
sys.path.insert(0, str(STRATEGY))
from partitions import CLASSES, decode, scan  # noqa: E402

# id: (an input in the class, an input not in it), written as in oracle/inputs
EXAMPLES = {
    "EP-V1": ("[null]", "[nul]"), "EP-V2": ("false", "fals"), "EP-V3": ("TRUE", "true"),
    "EP-V4": ("-Infinity", "inf"), "EP-I1": ("[nu]", "null"), "EP-I2": ("nulll", "null"),
    "EP-I3": ("undefined", "true"),
    "EP-V5": ("[-12]", "1.5"), "EP-V6": ("9223372036854775808", "9223372036854775807"),
    "EP-V7": ("1.5", "15"), "EP-V8": ("1e-5", "1.5"), "EP-I4": ("18446744073709551616", "18446744073709551615"),
    "EP-I5": ("01", "0"), "EP-I6": ("[1.]", "[1.0]"), "EP-I7": ("[12-3]", "[12,-3]"),
    "EP-V9": ('"abc"', '"\\n"'), "EP-V10": ('"a\\nb"', '"ab"'), "EP-V11": ('"\\u00e9"', '"\\ud800"'),
    "EP-V12": ('"\\ud83d\\ude00"', '"\\ud83d"'), "EP-V13": ("'a'", '"a"'),
    "EP-V14": ('"\\xc3\\xa9"', '"\\xc3"'), "EP-I8": ('"\\udc00"', '"\\ud83d\\ude00"'),
    "EP-I9": ('"\\x5cq"', '"\\n"'), "EP-I10": ('"a\\x01"', '"a"'), "EP-I11": ('"\\xc0\\x80"', '"\\xc3\\xa9"'),
    "EP-I12": ('"abc', '"abc"'),
    "EP-V15": ("[]", "[1]"), "EP-V16": ("[1,2]", "[1]"), "EP-V17": ('{"a":1,"b":2}', '{"a":1}'),
    "EP-V18": ('[{"a":[1]}]', "[1]"), "EP-I13": ("[1,]", "[1]"), "EP-I14": ("[1 2]", "[1,2]"),
    "EP-I15": ("[1}", "[1]"), "EP-I16": ("{a:1}", '{"a":1}'), "EP-I17": ("[1,", "[1]"),
    "EP-V19": ("[ 1 ]", "[1]"), "EP-V20": ("/* c */1", "1"), "EP-V21": ("1// c", "1"),
    "EP-I18": ("1/* c", "1/* c */"), "EP-I19": ("1/", "1/**/"), "EP-I20": ("1 2", "12"),
    "EP-I21": ("", " "), "EP-I22": (" \\x0a", ""), "EP-I23": ("[\\x00]", "[0]"),
    "EP-I24": ("\\xef\\xbb\\xbf{}", "{}"),
    "BVA-N1": ("9223372036854775807", "9223372036854775806"), "BVA-N2": ("9223372036854775808", "9223372036854775807"),
    "BVA-N3": ("-9223372036854775808", "-9223372036854775807"), "BVA-N4": ("-9223372036854775809", "-9223372036854775808"),
    "BVA-N5": ("18446744073709551615", "18446744073709551614"), "BVA-N6": ("18446744073709551616", "18446744073709551615"),
    "BVA-N7": ("-0", "1"), "BVA-N8": ("1e309", "1e308"), "BVA-N9": ("1e-400", "1e-300"),
    "BVA-U1": ('"\\xc2\\x80"', '"\\xc3\\xa9"'), "BVA-U2": ('"\\xe0\\xa0\\x80"', '"\\xe2\\x82\\xac"'),
    "BVA-U3": ('"\\xed\\x9f\\xbf"', '"\\xe2\\x82\\xac"'), "BVA-U4": ('"\\xf0\\x90\\x80\\x80"', '"\\xf0\\x9f\\x98\\x80"'),
    "BVA-U5": ('"\\xf4\\x90\\x80\\x80"', '"\\xf0\\x9f\\x98\\x80"'), "BVA-U6": ('"\\xc0\\x80"', '"\\xc3\\xa9"'),
    "BVA-U7": ('"\\xed\\xa0\\x80"', '"\\xed\\x9f\\xbf"'), "BVA-U8": ('"\\xf5\\x80"', '"\\xf4\\x80\\x80\\x80"'),
    "BVA-E1": ('"\\u0000"', '"\\u0001"'), "BVA-E2": ('"\\ud800"', '"\\ud801"'), "BVA-E3": ('"\\udfff"', '"\\udffe"'),
    "BVA-L1": ("[nu]", "[nul]"), "BVA-B1": ('"' + "a" * 32 + '"', '"' + "a" * 10 + '"'),
    "BVA-B2": ('"' + "a" * 33 + '"', '"' + "a" * 32 + '"'),
}


def nested(k: int) -> str:
    return "[" * k + "]" * k


for c in CLASSES:
    if c.id.startswith("BVA-D"):
        k = int(c.id.rsplit("-", 1)[1])
        EXAMPLES[c.id] = (nested(k), nested(k + 1))


def test_ids_are_unique_and_all_have_examples():
    ids = [c.id for c in CLASSES]
    assert len(ids) == len(set(ids))
    assert set(ids) == set(EXAMPLES)


@pytest.mark.parametrize("cls", CLASSES, ids=lambda c: c.id)
def test_class_takes_its_example_and_rejects_the_other(cls):
    inside, outside = EXAMPLES[cls.id]
    assert cls.test(scan(decode(inside))), inside
    assert not cls.test(scan(decode(outside))), outside


def test_decode_reads_escapes_like_the_recorder():
    assert decode("a\\x00b\\x5cx") == b"a\x00b\\x"


def test_check_reports_gaps(tmp_path):
    small = tmp_path / "small.txt"
    small.write_text("[1,2]\nnull\n")
    run = subprocess.run([sys.executable, str(STRATEGY / "check.py"), "--inputs", str(small), "--fail-on-gaps"],
                         capture_output=True, text=True)
    assert run.returncode == 1
    assert "Gaps (no input in the class):" in run.stdout and "EP-V2" in run.stdout
    full = subprocess.run([sys.executable, str(STRATEGY / "check.py"), "--fail-on-gaps"], capture_output=True, text=True)
    assert full.returncode == 0, full.stdout[-2000:]
