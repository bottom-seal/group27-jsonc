# Spec: the `null` and `boolean` states of `json_tokener_parse_ex`

Role B, method **SDD**. This spec was written first, from the baseline
(`d2ce61e`) source and nothing else. The SDD rewrite is then written from this
spec. It describes what the baseline does, quirks included: the gate requires
the rewrite to behave exactly the same.

## Entering the states

From `start`, the first character of a value chooses the state. The buffer
`tok->pb` is emptied and `tok->st_pos` set to 0, and the same character is
processed again in the new state (`goto redo_char`).

| First character | State |
| --- | --- |
| `n`, `N` | `null` (reads `null` or `NaN`) |
| `t`, `T`, `f`, `F` | `boolean` (reads `true` or `false`) |

This happens in strict mode too.

## Each character, in either state

Each state has two **literals**, tried in a fixed order:

| State | First literal | Second literal | Error on mismatch |
| --- | --- | --- | --- |
| `null` | `null` → value `NULL` (no object) | `NaN` → a double NaN | `json_tokener_error_parse_null` |
| `boolean` | `true` → boolean 1 | `false` → boolean 0 | `json_tokener_error_parse_boolean` |

For every character `c`:

1. Append `c` to `tok->pb`. If that fails: `json_tokener_error_memory`, stop.
2. A literal of length `L` **matches** when the first `min(st_pos + 1, L)`
   characters of `tok->pb` equal the literal's first characters. The compare
   ignores ASCII case unless `JSON_TOKENER_STRICT` is set.
3. Take the **first literal that matches**. The second is looked at only when
   the first does not match. If neither matches: the state's error, stop.
4. If `st_pos == L` for the literal taken, the value is complete (the current
   character is the one after the literal):
   - create the value. For `NaN`, `true`, `false`, if creating it fails:
     `json_tokener_error_memory`, stop, and the level's value is left as it was;
   - set the level's value (`current`) to it (`NULL` for `null`);
   - `saved_state = finish`, `state = eatws`, and process the same character
     again (`goto redo_char`).
5. Otherwise `st_pos++` and go to the next character.

## Consequences worth testing

- A literal is complete only when the character **after** it arrives, so
  `null` followed by end of input is decided by the end-of-input handling,
  not by this state.
- Matching is re-evaluated on every character against the whole buffer, so
  `nan` and `NAN` read as NaN when not strict.
- In strict mode `N` still enters the `null` state, `null` no longer matches
  it, and `NaN` does: **strict mode accepts `NaN`**. Kept as is.
- `nul`, `tru`, `fals` followed by another character fail with the state's
  error; a NaN mismatch reports `parse_null`, not a separate error.
- Mixed case such as `NuLl` or `tRUE` is accepted when not strict.

## Allowed implementation changes

Anything that keeps every point above: shared helpers, a table of literals,
one code path for both states. No new string literals for the words (the
existing `json_*_str` arrays are used), so the anti-cheat rule on new literals
is not triggered.

## Checked against the baseline

Parsed with the baseline library (`json_tokener_parse_ex`, whole string plus
its terminating NUL):

| Input | Not strict | Strict |
| --- | --- | --- |
| `null` | null | null |
| `NaN` | NaN | NaN |
| `nan`, `NAN` | NaN | `null expected` |
| `NuLl` | null | `null expected` |
| `tRUE` | true | `boolean expected` |
| `false` | false | false |
| `nul` | `unexpected end of data` | `unexpected end of data` |
| `tru!` | `boolean expected` | `boolean expected` |
| `nax` | `null expected` | `null expected` |
