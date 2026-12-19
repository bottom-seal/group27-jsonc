"""The Test Strategy's equivalence classes and boundary values, as code.

docs/test-strategy.md describes how the gate's inputs were designed. This
module states the same classes precisely, so check.py can count how many of
the gate's inputs fall into each one and list the classes no input covers.

Every class has:
  id      as used in docs/test-strategy.md (EP-V: valid class, EP-I: invalid
          class, BVA: a boundary value)
  area    the part of the tokener it is about
  text    what it means
  test    a function of the decoded input (an Input) -> bool

The classes are about the input text. How the text is fed (whole, in pieces,
under each flag set, with allocations failing, ...) is the other dimension of
the strategy; the recorder applies every way to every input, so it needs no
inputs of its own (see "Ways" in docs/test-strategy.md).
"""
import re
from dataclasses import dataclass, field

INT64_MAX = 2**63 - 1
UINT64_MAX = 2**64 - 1
DEFAULT_DEPTH = 32  # JSON_TOKENER_DEFAULT_DEPTH
PRINTBUF_START = 32  # printbuf_new(): the buffer a token is collected in starts at 32 bytes
# Nesting limits the recorder uses: json_tokener_new() and new_ex(1), (5), (64).
# A tokener with limit d accepts at most d - 1 levels of nesting.
DEPTH_LIMITS = (1, 5, DEFAULT_DEPTH, 64)

ESCAPE = re.compile(rb"\\x([0-9A-Fa-f]{2})")


def decode(line: str) -> bytes:
    """An input line as the recorder sees it: \\xNN is the byte 0xNN."""
    return ESCAPE.sub(lambda m: bytes([int(m.group(1), 16)]), line.encode("latin-1"))


@dataclass
class Input:
    """What the classes look at, found by one pass of a small lexer that
    follows json-c's lenient grammar (strings in "..." or '...', /* */ and
    // comments)."""
    raw: bytes
    strings: list = field(default_factory=list)  # raw bytes between the quotes, escapes kept
    numbers: list = field(default_factory=list)  # number tokens as text
    words: list = field(default_factory=list)  # letter runs outside strings (true, nul, NaN, ...)
    depth: int = 0  # deepest nesting of [ and {
    comments: list = field(default_factory=list)  # (kind, closed)
    unterminated_string: bool = False
    quotes: set = field(default_factory=set)  # quote characters used


def scan(raw: bytes) -> Input:
    info = Input(raw)
    i, depth, n = 0, 0, len(raw)
    while i < n:
        c = raw[i:i + 1]
        if c in (b'"', b"'"):
            info.quotes.add(c)
            j = i + 1
            while j < n and raw[j:j + 1] != c:
                j += 2 if raw[j:j + 1] == b"\\" else 1
            info.strings.append(raw[i + 1:min(j, n)])
            if j >= n:
                info.unterminated_string = True
            i = j + 1
        elif raw.startswith(b"/*", i):
            end = raw.find(b"*/", i + 2)
            info.comments.append(("block", end >= 0))
            i = n if end < 0 else end + 2
        elif raw.startswith(b"//", i):
            end = raw.find(b"\n", i)
            info.comments.append(("line", end >= 0))
            i = n if end < 0 else end + 1
        elif c in (b"[", b"{"):
            depth += 1
            info.depth = max(info.depth, depth)
            i += 1
        elif c in (b"]", b"}"):
            depth -= 1
            i += 1
        else:
            m = re.compile(rb"-?[0-9][0-9A-Za-z.+\-]*|-?\.[0-9][0-9A-Za-z.+\-]*").match(raw, i)
            if m and (i == 0 or not raw[i - 1:i].isalpha()):
                info.numbers.append(m.group(0).decode("latin-1"))
                i = m.end()
                continue
            m = re.compile(rb"[A-Za-z]+").match(raw, i)
            if m:
                info.words.append(m.group(0).decode("latin-1"))
                i = m.end()
                continue
            i += 1
    return info


def _int(text: str) -> "int | None":
    """The integer a plain integer token stands for; None for anything else.
    Longer than 40 digits is far outside every 64-bit range, so it is
    returned as just past it rather than converted."""
    if not re.fullmatch(r"-?(?:0|[1-9][0-9]*)", text):
        return None
    if len(text.lstrip("-")) > 40:
        return -(UINT64_MAX * 4) if text.startswith("-") else UINT64_MAX * 4
    return int(text)


def _utf8_sequences(info: Input) -> list:
    """Every byte >= 0x80 run inside strings, as bytes."""
    return [m.group(0) for s in info.strings for m in re.finditer(rb"[\x80-\xff]+", s)]


def _u_escapes(info: Input) -> list:
    return [int(h, 16) for s in info.strings for h in re.findall(rb"\\u([0-9A-Fa-f]{4})", s)]


def _starts_with(seqs: list, *prefixes: bytes) -> bool:
    return any(seq.startswith(p) for seq in seqs for p in prefixes)


def _word(info: Input, pattern: str) -> bool:
    return any(re.fullmatch(pattern, w) for w in info.words)


@dataclass(frozen=True)
class Class:
    id: str
    area: str
    text: str
    test: object


C = Class
CLASSES = [
    # --- Literals: null, true, false, NaN, Infinity --------------------------------
    C("EP-V1", "literal", "null", lambda x: _word(x, "null")),
    C("EP-V2", "literal", "true or false", lambda x: _word(x, "true|false")),
    C("EP-V3", "literal", "literal in another case (TRUE, Null): accepted unless STRICT", lambda x: _word(x, "(?i:true|false|null)") and not _word(x, "true|false|null")),
    C("EP-V4", "literal", "NaN, Infinity, -Infinity (json-c extensions)", lambda x: _word(x, "(?i:nan|infinity)")),
    C("EP-I1", "literal", "a literal cut short (nul, tru, fals, Infinit)", lambda x: _word(x, "(?i:n|nu|nul|t|tr|tru|f|fa|fal|fals|na|inf|infin|infinit)")),
    C("EP-I2", "literal", "a literal with extra letters (nulll, truee, NaNa)", lambda x: _word(x, "(?i:null|true|false|nan|infinity)[a-z]+")),
    C("EP-I3", "literal", "a word that is no literal (inf, undefined, x)", lambda x: any(not re.fullmatch("(?i:n|nu|nul|null|t|tr|tru|true|f|fa|fal|fals|false|na|nan|i|in|inf|infi|infin|infini|infinit|infinity|e|u)", w) for w in x.words)),
    # --- Numbers --------------------------------------------------------------------
    C("EP-V5", "number", "integer inside int64", lambda x: any(_int(t) is not None and -2**63 <= _int(t) <= INT64_MAX for t in x.numbers)),
    C("EP-V6", "number", "integer above int64 that fits uint64", lambda x: any(_int(t) is not None and INT64_MAX < _int(t) <= UINT64_MAX for t in x.numbers)),
    C("EP-V7", "number", "number with a fraction", lambda x: any(re.fullmatch(r"-?[0-9]+\.[0-9]+", t) for t in x.numbers)),
    C("EP-V8", "number", "number with an exponent (e, E, e+, e-)", lambda x: any(re.fullmatch(r"-?[0-9]+(\.[0-9]+)?[eE][+-]?[0-9]+", t) for t in x.numbers)),
    C("EP-I4", "number", "integer beyond uint64 or below int64 (ERANGE)", lambda x: any(_int(t) is not None and not -2**63 <= _int(t) <= UINT64_MAX for t in x.numbers)),
    C("EP-I5", "number", "leading zero (01, -00)", lambda x: any(re.fullmatch(r"-?0[0-9]+.*", t) for t in x.numbers)),
    C("EP-I6", "number", "incomplete number (-, 1., 1e, 1e+, .5)", lambda x: any(re.fullmatch(r"-|-?[0-9]+\.|-?[0-9.]+[eE][+-]?|-?\.[0-9]+", t) for t in x.numbers) or b"-" in x.raw and not x.numbers and not x.strings),
    C("EP-I7", "number", "junk inside a number (1x, 12-3, 1.2.3)", lambda x: any(re.search(r"[0-9][a-df-zA-DF-Z]|[0-9]-|\..*\.", t) for t in x.numbers)),
    # --- Strings --------------------------------------------------------------------
    C("EP-V9", "string", "plain ASCII string", lambda x: any(re.fullmatch(rb"[ -!#-\[\]-~]*", s) for s in x.strings)),
    C("EP-V10", "string", "short escapes (\\n \\t \\\" \\\\ \\/ \\b \\f \\r)", lambda x: any(re.search(rb'\\[ntr"\\/bf]', s) for s in x.strings)),
    C("EP-V11", "string", "\\u escape of a BMP character", lambda x: any(c < 0xD800 or c > 0xDFFF for c in _u_escapes(x))),
    C("EP-V12", "string", "surrogate pair (\\ud83d\\ude00)", lambda x: any(re.search(rb"\\u[dD][89abAB][0-9a-fA-F]{2}\\u[dD][c-fC-F][0-9a-fA-F]{2}", s) for s in x.strings)),
    C("EP-V13", "string", "single-quoted string (json-c extension, rejected by STRICT)", lambda x: b"'" in x.quotes),
    C("EP-V14", "string", "raw UTF-8 multi-byte character", lambda x: any(re.fullmatch(rb"(?:[\xc2-\xdf][\x80-\xbf]|[\xe0-\xef][\x80-\xbf]{2}|[\xf0-\xf4][\x80-\xbf]{3})+", q) for q in _utf8_sequences(x))),
    C("EP-I8", "string", "lone surrogate escape (\\ud800 alone, \\udc00 first)", lambda x: any(re.search(rb"\\u[dD][89abAB][0-9a-fA-F]{2}(?!\\u[dD][c-fC-F])|(?<![0-9a-fA-F]{2})\\u[dD][c-fC-F]", s) for s in x.strings)),
    C("EP-I9", "string", "bad escape (\\x, \\a, \\u12, \\uZZZZ)", lambda x: any(re.search(rb'\\(?![ntr"\\/bfu])|\\u(?![0-9a-fA-F]{4})', s) for s in x.strings)),
    C("EP-I10", "string", "control character inside a string (rejected by STRICT)", lambda x: any(re.search(rb"[\x01-\x1f]", s) for s in x.strings)),
    C("EP-I11", "string", "invalid UTF-8 (stray continuation, overlong, surrogate, > U+10FFFF)", lambda x: any(not re.fullmatch(rb"(?:[\xc2-\xdf][\x80-\xbf]|\xe0[\xa0-\xbf][\x80-\xbf]|[\xe1-\xec\xee\xef][\x80-\xbf]{2}|\xed[\x80-\x9f][\x80-\xbf]|\xf0[\x90-\xbf][\x80-\xbf]{2}|[\xf1-\xf3][\x80-\xbf]{3}|\xf4[\x80-\x8f][\x80-\xbf]{2})+", q) for q in _utf8_sequences(x))),
    C("EP-I12", "string", "string not closed before the end", lambda x: x.unterminated_string),
    # --- Containers -----------------------------------------------------------------
    C("EP-V15", "container", "empty array or object", lambda x: re.search(rb"\[\s*\]|\{\s*\}", x.raw) is not None),
    C("EP-V16", "container", "array with several elements", lambda x: re.search(rb"\[\s*[^\s\[\],]+\s*,\s*[^\s\],]", x.raw) is not None),
    C("EP-V17", "container", "object with several members", lambda x: re.search(rb'\{\s*["\'][^}]*,\s*["\']', x.raw) is not None),
    C("EP-V18", "container", "arrays and objects nested in each other", lambda x: re.search(rb"[\[{][^\]}]*[\[{]", x.raw) is not None),
    C("EP-I13", "container", "trailing comma ([1,] {\"a\":1,})", lambda x: re.search(rb",\s*[\]}]", x.raw) is not None),
    C("EP-I14", "container", "missing or wrong separator ([1 2], {\"a\" 1}, {\"a\",1})", lambda x: re.search(rb'\[\s*(?:[0-9]+|true|false|null)\s+[0-9"tfn\[{]|\{\s*"[^"]*"\s*[^:\s/]', x.raw) is not None),
    C("EP-I15", "container", "brackets that do not match ([1}, {\"a\":1])", lambda x: re.search(rb"\[[^\[\]{}]*\}|\{[^\[\]{}]*\]", x.raw) is not None),
    C("EP-I16", "container", "key that is not a string ({1:2}, {a:1})", lambda x: re.search(rb"\{\s*[A-Za-z0-9_\-]", x.raw) is not None),
    C("EP-I17", "container", "container not closed before the end", lambda x: x.raw.count(b"[") + x.raw.count(b"{") > x.raw.count(b"]") + x.raw.count(b"}") and not x.strings),
    # --- Whitespace, comments, document structure ------------------------------------
    C("EP-V19", "structure", "whitespace around tokens (space, tab, CR, LF)", lambda x: re.search(rb"[ \t\r\n]", x.raw) is not None),
    C("EP-V20", "structure", "closed block comment /* */", lambda x: ("block", True) in x.comments),
    C("EP-V21", "structure", "line comment //", lambda x: any(kind == "line" for kind, _ in x.comments)),
    C("EP-I18", "structure", "comment not closed (/* to the end)", lambda x: ("block", False) in x.comments),
    C("EP-I19", "structure", "a lone / that starts no comment", lambda x: re.search(rb"/(?![/*])", re.sub(rb"/\*.*?\*/|//[^\n]*", b"", x.raw, flags=re.S)) is not None and not x.strings),
    C("EP-I20", "structure", "text after a complete value (1 2, {}x): STRICT and trailing flags", lambda x: re.fullmatch(rb"\s*(?:-?[0-9]+|true|false|null|\{\}|\[\]|\"[^\"\\]*\")(?:\s+[^\s/]|[^\s0-9.eE+\-/]).*", x.raw, re.S) is not None),
    C("EP-I21", "structure", "empty input", lambda x: x.raw == b""),
    C("EP-I22", "structure", "only whitespace", lambda x: x.raw != b"" and x.raw.strip() == b""),
    C("EP-I23", "structure", "embedded NUL byte", lambda x: b"\x00" in x.raw),
    C("EP-I24", "structure", "byte order mark before the document", lambda x: x.raw.startswith(b"\xef\xbb\xbf")),
    # --- Boundary values ------------------------------------------------------------
    *[C(f"BVA-D{limit}-{k}", "depth", f"nesting {k} under limit {limit} ({'at' if k == limit - 1 else 'over' if k >= limit else 'under'} the limit)",
        (lambda k: lambda x: x.depth == k)(k))
      for limit in DEPTH_LIMITS for k in (limit - 2, limit - 1, limit) if k >= 0],
    C("BVA-N1", "number", "INT64_MAX 9223372036854775807", lambda x: any(_int(t) == INT64_MAX for t in x.numbers)),
    C("BVA-N2", "number", "INT64_MAX + 1", lambda x: any(_int(t) == INT64_MAX + 1 for t in x.numbers)),
    C("BVA-N3", "number", "INT64_MIN -9223372036854775808", lambda x: any(_int(t) == -2**63 for t in x.numbers)),
    C("BVA-N4", "number", "INT64_MIN - 1", lambda x: any(_int(t) == -2**63 - 1 for t in x.numbers)),
    C("BVA-N5", "number", "UINT64_MAX 18446744073709551615", lambda x: any(_int(t) == UINT64_MAX for t in x.numbers)),
    C("BVA-N6", "number", "UINT64_MAX + 1", lambda x: any(_int(t) == UINT64_MAX + 1 for t in x.numbers)),
    C("BVA-N7", "number", "zero and negative zero (0, -0, 0.0)", lambda x: any(t in ("0", "-0", "0.0", "-0.0") for t in x.numbers)),
    C("BVA-N8", "number", "largest double and past it (1.7976931348623157e308, 1e309)", lambda x: any(re.fullmatch(r"-?1\.797693134862315[0-9]*e\+?308|-?[0-9.]+e\+?(309|[4-9][0-9]{2})", t) for t in x.numbers)),
    C("BVA-N9", "number", "smallest subnormal and below it (4.9e-324, 1e-400)", lambda x: any(re.fullmatch(r"-?(4\.9|5)e-324|-?[0-9.]+e-(3[3-9][0-9]|[4-9][0-9]{2})", t) for t in x.numbers)),
    C("BVA-U1", "utf8", "U+007F / U+0080: last 1-byte, first 2-byte", lambda x: b"\x7f" in b"".join(x.strings) or _starts_with(_utf8_sequences(x), b"\xc2\x80") or any(c in (0x7F, 0x80) for c in _u_escapes(x))),
    C("BVA-U2", "utf8", "U+07FF / U+0800: last 2-byte, first 3-byte", lambda x: _starts_with(_utf8_sequences(x), b"\xdf\xbf", b"\xe0\xa0\x80") or any(c in (0x7FF, 0x800) for c in _u_escapes(x))),
    C("BVA-U3", "utf8", "U+D7FF / U+E000 around the surrogates", lambda x: _starts_with(_utf8_sequences(x), b"\xed\x9f\xbf", b"\xee\x80\x80") or any(c in (0xD7FF, 0xE000) for c in _u_escapes(x))),
    C("BVA-U4", "utf8", "U+FFFF / U+10000: last 3-byte, first 4-byte", lambda x: _starts_with(_utf8_sequences(x), b"\xef\xbf\xbf", b"\xf0\x90\x80\x80") or any(c == 0xFFFF for c in _u_escapes(x))),
    C("BVA-U5", "utf8", "U+10FFFF / U+110000: last code point and past it", lambda x: _starts_with(_utf8_sequences(x), b"\xf4\x8f\xbf\xbf", b"\xf4\x90\x80\x80")),
    C("BVA-U6", "utf8", "overlong encodings (C0 80, E0 9F BF, F0 8F BF BF)", lambda x: _starts_with(_utf8_sequences(x), b"\xc0", b"\xc1", b"\xe0\x80", b"\xe0\x9f", b"\xf0\x80", b"\xf0\x8f")),
    C("BVA-U7", "utf8", "encoded surrogates ED A0 80 .. ED BF BF", lambda x: _starts_with(_utf8_sequences(x), b"\xed\xa0", b"\xed\xbf")),
    C("BVA-U8", "utf8", "lead bytes just outside the valid range (C1, F5, FF)", lambda x: _starts_with(_utf8_sequences(x), b"\xc1", b"\xf5", b"\xff")),
    C("BVA-E1", "escape", "\\u0000 (ends a key in json-c)", lambda x: 0 in _u_escapes(x)),
    C("BVA-E2", "escape", "\\uD800 / \\uDBFF: first and last high surrogate", lambda x: any(c in (0xD800, 0xDBFF) for c in _u_escapes(x))),
    C("BVA-E3", "escape", "\\uDC00 / \\uDFFF: first and last low surrogate", lambda x: any(c in (0xDC00, 0xDFFF) for c in _u_escapes(x))),
    C("BVA-L1", "literal", "every prefix of each literal (n, nu, nul; t, tr, tru; ...)", lambda x: _word(x, "n|nu|t|tr|f|fa|fal")),
    C("BVA-B1", "buffer", f"a token exactly {PRINTBUF_START} bytes long (printbuf's first size)", lambda x: any(len(s) in (PRINTBUF_START - 1, PRINTBUF_START) for s in x.strings) or any(len(t) in (PRINTBUF_START - 1, PRINTBUF_START) for t in x.numbers)),
    C("BVA-B2", "buffer", f"a token one byte past it ({PRINTBUF_START + 1} bytes)", lambda x: any(len(s) == PRINTBUF_START + 1 for s in x.strings) or any(len(t) == PRINTBUF_START + 1 for t in x.numbers)),
]


def classify(lines: list) -> dict:
    """Class id -> indexes of the inputs in it."""
    infos = [scan(decode(line)) for line in lines]
    return {c.id: [i for i, info in enumerate(infos) if c.test(info)] for c in CLASSES}
