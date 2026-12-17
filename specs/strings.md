# Spec: the `string` and `object_field` states of `json_tokener_parse_ex`

Role B, method **SDD**. Written first, from the baseline (`d2ce61e`) source
only, then checked against the baseline library (table at the end). The SDD
rewrite of these two states is written from this spec. It describes what the
baseline does, quirks included.

## Entering the states

- `string`: from `start` on `"`, or on `'` when not strict (in strict mode `'`
  is `json_tokener_error_parse_unexpected`). `tok->quote_char` is set to that
  character and the buffer `tok->pb` is emptied. Reading starts at the next
  character.
- `object_field`: after `{` or `,` inside an object, on `"` or (not strict)
  `'`, the same way. It reads an object **key**.
- Both are also re-entered from `string_escape` / `escape_unicode` after an
  escape sequence, with `pb` keeping what was read so far.

## Reading, in either state

Characters are read in a tight loop. A run of plain characters is copied to
`pb` in one call when the loop stops. For the current character `c`:

1. **`c == quote_char`** (the closing quote): copy the run to `pb`, then
   - `string`: the value becomes `json_object_new_string_len(pb->buf,
     pb->bpos)` (keeps an embedded NUL); `saved_state = finish`;
   - `object_field`: the key becomes `strdup(pb->buf)` (**stops at an
     embedded NUL**); `saved_state = object_field_end`;

   then `state = eatws`. If the allocation fails:
   `json_tokener_error_memory`, stop. The character is consumed by the main
   loop as usual.
2. **`c == '\\'`**: copy the run to `pb`; `saved_state` = the state we are in
   (so the escape returns here); `state = string_escape`. The `\` is consumed
   by the main loop.
3. **Strict and `(unsigned char)c <= 0x1f`**: `json_tokener_error_parse_string`,
   stop, without copying the run.
4. Otherwise advance one character. The loop stops, copies the run to `pb`
   (including the character just passed) and returns from the parser, when:
   - the character just passed was NUL (`c == 0`), with `tok->err` unchanged;
   - the end of this chunk was reached: `json_tokener_continue`;
   - with `JSON_TOKENER_VALIDATE_UTF8`, the next byte is not valid UTF-8:
     `json_tokener_error_parse_utf8_string`.

   Otherwise `c` becomes the next character and the loop goes on.

Every stop goes through the common exit, where a stop on a NUL character
turns into `json_tokener_error_parse_eof` (the value is not finished).

## Consequences worth testing

- A string may be split across calls (`json_tokener_continue`), and the parts
  are joined in `pb`.
- Inside a single-quoted string a `"` is an ordinary character, and the other
  way round.
- A NUL byte inside a string ends parsing with `unexpected end of data`, in
  both modes: in strict mode the control-character error is replaced by it at
  the common exit. The reported end offset differs (strict stops before the
  NUL, not strict after it).
- Tab and other control characters are kept when not strict.
- `\u0000` in a key cuts the key; in a value it is kept.
- An unknown escape (`\x`) is `json_tokener_error_parse_string` (set by
  `string_escape`, not by these states).

## Allowed implementation changes

Anything that keeps every point above: one code path for both states, the
loop moved into a helper, a lookup for the stop characters. The order of the
three checks in a step (quote, backslash, strict control) and the order of
the three ways to stop in step 4 must stay.

## Checked against the baseline

`json_tokener_parse_ex` on the baseline library; "len" is the length passed.

| Input | Flags | Result | Error | End offset |
| --- | --- | --- | --- | --- |
| `"ab"` + NUL, len 5 | | `"ab"` | success | 4 |
| `"a` NUL `b"`, len 5 | | none | unexpected end of data | 3 |
| `"a` NUL `b"`, len 5 | strict | none | unexpected end of data | 2 |
| `"a` TAB `b"` | strict | none | invalid string sequence | 2 |
| `"a` TAB `b"` | | `"a\tb"` | success | 5 |
| `'ab'` | strict | none | unexpected character | 0 |
| `'ab'` | | `"ab"` | success | 4 |
| `'a"b'` | | `"a\"b"` | success | 5 |
| `{"k\u0000x":"v\u0000w"}` | | `{"k":"v\u0000w"}` | success | 23 |
| `"abc`, len 4 | | none | continue | 4 |
| `"ab\x"` | | none | invalid string sequence | 4 |
| `"` 0xFF `"` | validate UTF-8 | none | invalid utf-8 string | 1 |
| `"ab` then `c"` + NUL (two calls) | | `"abc"` | success | 2 |
