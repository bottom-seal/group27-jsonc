"""Which part of the gate an answer comes from.

The recorder (oracle/recorder.c) names every answer by the way it called the
tokener ("oneshot/strict", "split12/utf8", "oom3/default", ...). This module
groups those names into the gate's layers, so a mutant or a rewrite that the
gate catches can be credited to the layers that saw the difference.
"""
import re

# (layer, what it adds, pattern on the way name). First match wins.
LAYERS = [
    ("memory", "an allocation fails on purpose (oom, oomb, oomv, oomnew)",
     re.compile(r"^(?:oomb?\d+|oomv\d+|api/oomnew\d+)/")),
    ("locale", "parsing under de_DE.UTF-8, whose decimal point is ','",
     re.compile(r"^de_DE")),
    ("pieces", "the text fed in pieces: byte by byte, or cut in two at every point",
     re.compile(r"^(?:bytewise|split\d+)")),
    ("documents", "several documents or tokeners: streams, two tokeners in turns, two settings",
     re.compile(r"^(?:stream\d+|turns-with-|two/)")),
    ("reset", "one tokener reused with json_tokener_reset(), and reset after an error",
     re.compile(r"^(?:reuse|afterreset)/")),
    ("one-call", "one call per input: every flag set, len = -1, no final NUL, depth limits, API edge cases",
     re.compile(r".")),
]
LAYER_NAMES = [name for name, _, _ in LAYERS]
# Not answers: ways a candidate is caught without a differing answer.
EVENTS = {
    "crash": "crashed, or a sanitizer (ASan/UBSan/LSan) reported an error",
    "timeout": "ran past the gate's time limit",
    "output": "printed to stdout, or read a different number of inputs",
}

FLAG_SETS = ("default", "strict", "utf8", "strict+utf8", "strict+trailing", "strict+trailing+utf8",
             "trailing", "trailing+utf8")


def layer(way: str) -> str:
    for name, _, pattern in LAYERS:
        if pattern.search(way):
            return name
    raise AssertionError(way)  # the last pattern matches everything


def flag_set(way: str) -> str:
    """The flag set an answer was given under; "default" when the way has no
    flags of its own (parse, verbose, depth<n>, api/...)."""
    last = way.rsplit("/", 1)[-1]
    return last if last in FLAG_SETS else "default"
