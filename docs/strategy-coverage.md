5710 inputs from 6 files; 79 of 79 classes covered (BVA 34/34, EP-I 24/24, EP-V 21/21).

| Id | Area | Class | Inputs | Files | Shortest |
|---|---|---|---|---|---|
| EP-V1 | literal | null | 144 | core 76, neighbours 67, multi 1 | `null` |
| EP-V2 | literal | true or false | 117 | core 113, neighbours 3, multi 1 | `true` |
| EP-V3 | literal | literal in another case (TRUE, Null): accepted unless STRICT | 63 | core 57, neighbours 6 | `TRUE` |
| EP-V4 | literal | NaN, Infinity, -Infinity (json-c extensions) | 423 | core 273, neighbours 149, multi 1 | `NaN` |
| EP-I1 | literal | a literal cut short (nul, tru, fals, Infinit) | 271 | core 261, neighbours 10 | `Na` |
| EP-I2 | literal | a literal with extra letters (nulll, truee, NaNa) | 83 | core 71, neighbours 12 | `truex {}` |
| EP-I3 | literal | a word that is no literal (inf, undefined, x) | 1116 | core 676, neighbours 439, fuzz 1 | `TU` |
| EP-V5 | number | integer inside int64 | 1933 | core 1182, neighbours 733, multi 8, large 4, fuzz 3, strategy 3 | `1` |
| EP-V6 | number | integer above int64 that fits uint64 | 92 | core 50, neighbours 38, strategy 4 | `9223372036854775808` |
| EP-V7 | number | number with a fraction | 204 | neighbours 102, core 99, fuzz 2, multi 1 | `1.5` |
| EP-V8 | number | number with an exponent (e, E, e+, e-) | 530 | core 277, neighbours 252, multi 1 | `0E0` |
| EP-I4 | number | integer beyond uint64 or below int64 (ERANGE) | 84 | core 80, strategy 2, large 1, neighbours 1 | `18446744073709551616` |
| EP-I5 | number | leading zero (01, -00) | 96 | core 70, neighbours 26 | `01` |
| EP-I6 | number | incomplete number (-, 1., 1e, 1e+, .5) | 592 | core 412, neighbours 179, multi 1 | `1.` |
| EP-I7 | number | junk inside a number (1x, 12-3, 1.2.3) | 236 | neighbours 166, core 68, fuzz 2 | `9d` |
| EP-V9 | string | plain ASCII string | 1094 | core 715, neighbours 367, multi 5, large 3, strategy 3, fuzz 1 | `"` |
| EP-V10 | string | short escapes (\n \t \" \\ \/ \b \f \r) | 251 | core 242, neighbours 9 | `"a\/b"` |
| EP-V11 | string | \u escape of a BMP character | 370 | core 355, neighbours 14, large 1 | `"\u0000"` |
| EP-V12 | string | surrogate pair (\ud83d\ude00) | 56 | core 56 | `"\ud800\udc00"` |
| EP-V13 | string | single-quoted string (json-c extension, rejected by STRICT) | 269 | core 244, neighbours 24, multi 1 | `'s` |
| EP-V14 | string | raw UTF-8 multi-byte character | 176 | core 175, fuzz 1 | `"Ã©"` |
| EP-I8 | string | lone surrogate escape (\ud800 alone, \udc00 first) | 219 | core 214, neighbours 5 | `"\ud83d"` |
| EP-I9 | string | bad escape (\x, \a, \u12, \uZZZZ) | 242 | core 229, neighbours 13 | `{"\x5c` |
| EP-I10 | string | control character inside a string (rejected by STRICT) | 404 | core 403, neighbours 1 | `'\x0d'` |
| EP-I11 | string | invalid UTF-8 (stray continuation, overlong, surrogate, > U+10FFFF) | 599 | core 598, fuzz 1 | `"\xcd` |
| EP-I12 | string | string not closed before the end | 422 | core 278, neighbours 142, fuzz 2 | `"` |
| EP-V15 | container | empty array or object | 685 | core 376, neighbours 304, strategy 3, fuzz 1, large 1 | `[]` |
| EP-V16 | container | array with several elements | 1117 | core 711, neighbours 400, fuzz 2, large 2, multi 2 | `[5,5` |
| EP-V17 | container | object with several members | 388 | core 345, neighbours 42, large 1 | `{"":1,"":1,}` |
| EP-V18 | container | arrays and objects nested in each other | 1306 | core 926, neighbours 370, strategy 5, fuzz 2, multi 2, large 1 | `[{` |
| EP-I13 | container | trailing comma ([1,] {"a":1,}) | 488 | core 381, neighbours 106, fuzz 1 | `[,]` |
| EP-I14 | container | missing or wrong separator ([1 2], {"a" 1}, {"a",1}) | 100 | core 52, neighbours 48 | `{"{"a"` |
| EP-I15 | container | brackets that do not match ([1}, {"a":1]) | 118 | core 118 | `{]` |
| EP-I16 | container | key that is not a string ({1:2}, {a:1}) | 130 | core 128, neighbours 2 | `{1:1}` |
| EP-I17 | container | container not closed before the end | 541 | core 355, neighbours 186 | `[` |
| EP-V19 | structure | whitespace around tokens (space, tab, CR, LF) | 2486 | core 1843, neighbours 630, multi 10, large 2, fuzz 1 | ` ` |
| EP-V20 | structure | closed block comment /* */ | 1529 | core 991, neighbours 536, large 1, multi 1 | `12/**/` |
| EP-V21 | structure | line comment // | 569 | core 546, neighbours 23 | `// c` |
| EP-I18 | structure | comment not closed (/* to the end) | 575 | core 336, neighbours 239 | `1/*` |
| EP-I19 | structure | a lone / that starts no comment | 501 | neighbours 280, core 221 | `/ ` |
| EP-I20 | structure | text after a complete value (1 2, {}x): STRICT and trailing flags | 174 | neighbours 103, core 64, multi 4, fuzz 3 | `1]` |
| EP-I21 | structure | empty input | 1 | core 1 | `` |
| EP-I22 | structure | only whitespace | 8 | core 8 | ` ` |
| EP-I23 | structure | embedded NUL byte | 8 | core 7, fuzz 1 | `[\x00]` |
| EP-I24 | structure | byte order mark before the document | 2 | core 2 | `\xef\xbb\xbf` |
| BVA-D1-0 | depth | nesting 0 under limit 1 (at the limit) | 2309 | core 1338, neighbours 954, multi 6, large 4, strategy 4, fuzz 3 | `` |
| BVA-D1-1 | depth | nesting 1 under limit 1 (over the limit) | 2275 | core 1306, neighbours 956, large 4, multi 4, strategy 3, fuzz 2 | `[` |
| BVA-D5-3 | depth | nesting 3 under limit 5 (under the limit) | 228 | core 177, neighbours 50, multi 1 | `{"":[[K` |
| BVA-D5-4 | depth | nesting 4 under limit 5 (at the limit) | 124 | core 113, neighbours 10, fuzz 1 | `Z[[[[]]]]]` |
| BVA-D5-5 | depth | nesting 5 under limit 5 (over the limit) | 50 | core 40, neighbours 10 | `[[[[[]]]]]` |
| BVA-D32-30 | depth | nesting 30 under limit 32 (under the limit) | 1 | core 1 | `[[[[[[[[[[[[[[[[[[[[[[[[[[[null[[[` |
| BVA-D32-31 | depth | nesting 31 under limit 32 (at the limit) | 1 | large 1 | `[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[]]]]]]...` |
| BVA-D32-32 | depth | nesting 32 under limit 32 (over the limit) | 2 | core 2 | `[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[R` |
| BVA-D64-62 | depth | nesting 62 under limit 64 (under the limit) | 1 | strategy 1 | `[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[...` |
| BVA-D64-63 | depth | nesting 63 under limit 64 (at the limit) | 2 | strategy 2 | `[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[...` |
| BVA-D64-64 | depth | nesting 64 under limit 64 (over the limit) | 2 | strategy 2 | `[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[...` |
| BVA-N1 | number | INT64_MAX 9223372036854775807 | 3 | core 2, neighbours 1 | `9223372036854775807` |
| BVA-N2 | number | INT64_MAX + 1 | 29 | core 27, neighbours 2 | `9223372036854775808` |
| BVA-N3 | number | INT64_MIN -9223372036854775808 | 23 | core 23 | `/**/-9223372036854775808` |
| BVA-N4 | number | INT64_MIN - 1 | 2 | strategy 2 | `-9223372036854775809` |
| BVA-N5 | number | UINT64_MAX 18446744073709551615 | 3 | strategy 3 | `18446744073709551615` |
| BVA-N6 | number | UINT64_MAX + 1 | 36 | core 36 | `18446744073709551616` |
| BVA-N7 | number | zero and negative zero (0, -0, 0.0) | 454 | core 324, neighbours 129, large 1 | `-0` |
| BVA-N8 | number | largest double and past it (1.7976931348623157e308, 1e309) | 71 | core 54, neighbours 17 | `1e400` |
| BVA-N9 | number | smallest subnormal and below it (4.9e-324, 1e-400) | 42 | core 33, neighbours 9 | ` 1e-400/*x` |
| BVA-U1 | utf8 | U+007F / U+0080: last 1-byte, first 2-byte | 14 | core 14 | `["\x7f"]` |
| BVA-U2 | utf8 | U+07FF / U+0800: last 2-byte, first 3-byte | 6 | core 4, neighbours 2 | `"\u0800"` |
| BVA-U3 | utf8 | U+D7FF / U+E000 around the surrogates | 1 | core 1 | `"\xed\x9f\xbf"` |
| BVA-U4 | utf8 | U+FFFF / U+10000: last 3-byte, first 4-byte | 9 | core 7, neighbours 2 | `"\uffff"` |
| BVA-U5 | utf8 | U+10FFFF / U+110000: last code point and past it | 3 | core 3 | `"\xf4\x8f\xbf\xbf"` |
| BVA-U6 | utf8 | overlong encodings (C0 80, E0 9F BF, F0 8F BF BF) | 13 | core 13 | `"\xc1\xbf"` |
| BVA-U7 | utf8 | encoded surrogates ED A0 80 .. ED BF BF | 24 | core 24 | `"\xed\xa0\x80"` |
| BVA-U8 | utf8 | lead bytes just outside the valid range (C1, F5, FF) | 256 | core 256 | `["\xff"]` |
| BVA-E1 | escape | \u0000 (ends a key in json-c) | 167 | core 167 | `"\u0000"` |
| BVA-E2 | escape | \uD800 / \uDBFF: first and last high surrogate | 15 | core 15 | `["\x5cud800"]` |
| BVA-E3 | escape | \uDC00 / \uDFFF: first and last low surrogate | 3 | core 3 | `"\ud800\udc00"` |
| BVA-L1 | literal | every prefix of each literal (n, nu, nul; t, tr, tru; ...) | 40 | core 37, neighbours 3 | `n"` |
| BVA-B1 | buffer | a token exactly 32 bytes long (printbuf's first size) | 38 | core 38 | `[-123123123123123123123123123123]` |
| BVA-B2 | buffer | a token one byte past it (33 bytes) | 11 | core 11 | `-12345234567890345678901234567890` |
