# Spec: the `number` state of `json_tokener_parse_ex`

Role B, method **SDD**. Written first, from the baseline (`d2ce61e`) source
only, then checked against the baseline library (tables at the end). The SDD
rewrite of this state is written from this spec. It describes what the
baseline does, quirks included.

## Entering the state

From `start` on a digit `0`–`9` or `-`: `tok->pb` is emptied,
`tok->is_double = 0`, and the same character is processed in `number`.
The state is re-entered with `pb` non-empty when a number was cut by the end
of an earlier chunk.

## 1. Flags at entry

Four values steer which characters are accepted: `is_exponent` (0),
`neg_sign_ok` (1), `pos_sign_ok` (0) and `tok->is_double` (kept from entry or
from the earlier chunk).

If `pb` is not empty (a continued number), find the first `e` in `pb`, or if
none the first `E`. If one is found: `is_exponent = 1`; both sign flags are 1
when that `e`/`E` is the last character of `pb`, otherwise both are 0.

## 2. Reading characters

A run of characters is collected (not yet copied to `pb`). While `c` is not
NUL and is one of:

| Character | Accepted when |
| --- | --- |
| `0`–`9` | always |
| `e`, `E` | `!is_exponent` |
| `-` | `neg_sign_ok` |
| `+` | `pos_sign_ok` |
| `.` | `!tok->is_double` |

do, in this order:

1. both sign flags become 0; the run grows by one;
2. on `.`: `is_double = 1`, both sign flags 1;
   on `e`/`E`: `is_exponent = 1`, `is_double = 1`, both sign flags 1;
3. advance (as the parser's `ADVANCE_CHAR` + `PEEK_CHAR`). If that ends the
   input (the character passed was NUL, end of chunk, or bad UTF-8, with
   `tok->err` set as `PEEK_CHAR` sets it): copy the run to `pb` and return
   from the parser. The number continues in the next call (section 1).

Note: a `.` sets both sign flags, so the whole of `1.-5` is read; it then
fails in 3.6 because it is not a valid double.

## 3. After the run, in this order

1. **Early error.** If `tok->depth > 0` and `c` is none of `,` `]` `}` `/`
   `I` `i` or whitespace: `json_tokener_error_parse_number`, stop. (At depth 0
   the number is taken as it is and the next character is left for later.)
2. Copy the run to `pb` if it is not empty.
3. **`-Infinity`.** If `pb` starts with `-`, the run had at most 1 character,
   and `c` is `i` or `I`: `state = inf`, `st_pos = 0`, process `c` again.
4. **Strict grammar.** With `JSON_TOKENER_STRICT`, `pb` must be exactly
   `[ - ] int [ frac ] [ exp ]` (RFC 8259): `int` is `0` or a digit 1–9 then
   digits; `frac` is `.` and at least one digit; `exp` is `e`/`E`, an optional
   `+`/`-`, and at least one digit; nothing after. Otherwise
   `json_tokener_error_parse_number`, stop.
5. **Trim.** If `is_double` and not strict: while `pb` is longer than 1
   character and ends in `e`, `E`, `-` or `+`, drop that last character.
6. **Make the value**, the first that applies:
   - not `is_double`, `pb` starts with `-`, `json_parse_int64` succeeds →
     int64; but if `errno == ERANGE` in strict mode: error (below);
   - not `is_double`, `pb` does not start with `-`, `json_parse_uint64`
     succeeds → int64 if it is at most `INT64_MAX`, else uint64; same
     `ERANGE` rule;
   - `is_double` and `json_tokener_parse_double(pb)` succeeds → double, made
     with `json_object_new_double_s` so the original text is kept for output;
   - otherwise `json_tokener_error_parse_number`, stop.

   The `ERANGE` error is `json_tokener_error_parse_number`, and if `c` is NUL
   `state` is also set to `finish` before stopping. If making the object
   fails: `current = NULL`, `json_tokener_error_memory`, stop.
7. `current` = the value, `saved_state = finish`, `state = eatws`, process `c`
   again.

Every stop goes through the common exit, where a stop with `c == NUL` and an
unfinished value becomes `json_tokener_error_parse_eof`. That is why many
strict-mode errors at the end of input read `unexpected end of data`.

## Allowed implementation changes

Anything that keeps every point above: the character test as a function or
table, helpers for sections 1, 3.4, 3.5 and 3.6. The order of the steps in
section 3, and the order of the value kinds in 3.6, must stay.

## Checked against the baseline

Whole string plus its terminating NUL, in one call.

| Input | Not strict | Strict |
| --- | --- | --- |
| `0`, `-0`, `12` | int | int |
| `007` | int 7 | `unexpected end of data` |
| `1.5`, `1e5`, `1E-2` | double, text kept | same |
| `1.`, `2.e3` | double `1.`, `2.e3` | `unexpected end of data` |
| `.5` | `unexpected character` (not a number start) | same |
| `-` | `unexpected end of data` | same |
| `1e`, `1.5e` | double `1`, `1.5` | `unexpected end of data` |
| `123e+` | double `123` | `unexpected end of data` |
| `1e+-3` | double `1` (stops at `-`) | `number expected` |
| `1-2`, `1x` | int 1 (rest left over) | `unexpected character` |
| `1.2.3`, `1e5e` | double `1.2`, `1e5` | `unexpected character` |
| `-Infinity` | double `-Infinity` | same |
| `-i` | `unexpected end of data` | `unexpected character` |
| `9223372036854775807`, `…808` | int | int |
| `18446744073709551616` | int, clamped to `18446744073709551615` | `number expected` |
| `-9223372036854775809` | int, clamped to `-9223372036854775808` | `number expected` |
| `1.-5` | `unexpected end of data` (read whole, not a double) | same |
| `[1.-5]` | `number expected` | same |
| `[1x]`, `[-]` | `number expected` | same |
| `[1,2]` | `[1,2]` | same |

Split across two calls (first part without NUL, second with):

| Parts | Result |
| --- | --- |
| `1e` + `-3` | `1e-3` |
| `1e5` + `-3` | `1e5` (the `-` is not accepted after the exponent digit) |
| `12` + `.5` | `12.5` |
| `1.` + `5` | `1.5` |
| `-` + `5` | `-5` |
