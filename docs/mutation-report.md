# Mutation testing of the gate

450 mutants of the baseline `json_tokener.c`.

| Status | Count | Meaning |
|---|---|---|
| killed | 268 | an answer differs from the baseline's |
| crash | 71 | crash or sanitizer report |
| timeout | 11 | past the gate's time limit |
| survived | 23 | the gate passes it |
| werror | 61 | json-c's `-Werror` build rejects a new warning |
| unviable | 4 | does not compile |
| equivalent | 7 | same machine code as the original (-O2) |
| duplicate | 5 | same machine code as an earlier mutant |

**Mutation score: 93.8%** (350 of 373 mutants that compile and are not equivalent; 95% CI 90.9% to 95.9%). Counting the `-Werror` rejections as caught: 94.7%.

## Which layer of the gate catches them

Of the caught mutants, how many each layer sees, and how many only that layer sees.

| Layer | What it adds | Detects | Only this one |
|---|---|---|---|
| memory | an allocation fails on purpose (oom, oomb, oomv, oomnew) | 197 | 11 |
| locale | parsing under de_DE.UTF-8, whose decimal point is ',' | 241 | 2 |
| pieces | the text fed in pieces: byte by byte, or cut in two at every point | 276 | 1 |
| documents | several documents or tokeners: streams, two tokeners in turns, two settings | 280 | 2 |
| reset | one tokener reused with json_tokener_reset(), and reset after an error | 273 | 0 |
| one-call | one call per input: every flag set, len = -1, no final NUL, depth limits, API edge cases | 272 | 2 |
| crash | crashed, or a sanitizer (ASan/UBSan/LSan) reported an error | 71 | 46 |
| timeout | ran past the gate's time limit | 11 | 7 |
| output | printed to stdout, or read a different number of inputs | 0 | 0 |

Adding the layers one at a time (the sanitizers and time limit always on):

| Gate with | Caught | Score |
|---|---|---|
| + one-call | 328 | 87.9% |
| + reset | 330 | 88.5% |
| + documents | 336 | 90.1% |
| + pieces | 337 | 90.3% |
| + locale | 339 | 90.9% |
| + memory | 350 | 93.8% |

31 of 268 killed mutants show only under a non-default flag set (STRICT, VALIDATE_UTF8, ALLOW_TRAILING_CHARS).

## Which input file catches them

| Input file | Detects | Only this one |
|---|---|---|
| core | 338 | 106 |
| neighbours | 216 | 0 |
| multi | 122 | 0 |
| fuzz | 105 | 1 |
| large | 97 | 0 |
| strategy | 78 | 0 |
| api | 14 | 4 |

## By operator

| Operator | Made | -Werror | Judged | Caught | Score |
|---|---|---|---|---|---|
| AOR | 20 | 0 | 16 | 16 | 100.0% |
| CRP | 95 | 2 | 88 | 82 | 93.2% |
| LCR | 40 | 16 | 24 | 24 | 100.0% |
| ROR | 81 | 0 | 79 | 72 | 91.1% |
| SDL | 194 | 43 | 146 | 136 | 93.2% |
| UOD | 20 | 0 | 20 | 20 | 100.0% |

## By function

| Function | Made | Judged | Score |
|---|---|---|---|
| `json_tokener_parse_ex` | 363 | 310 | 93.5% |
| `json_tokener_validate_utf8` | 35 | 26 | 100.0% |
| `json_tokener_new_ex` | 12 | 10 | 100.0% |
| `is_hex_char` | 7 | 5 | 100.0% |
| `json_tokener_parse_double` | 5 | 1 | 100.0% |
| `json_tokener_parse_verbose` | 5 | 5 | 80.0% |
| `json_tokener_reset` | 5 | 5 | 100.0% |
| `is_ws_char` | 4 | 1 | 100.0% |
| `json_tokener_error_desc` | 4 | 3 | 100.0% |
| `json_tokener_free` | 2 | 2 | 100.0% |
| `json_tokener_parse` | 2 | 0 | - |
| `json_tokener_reset_level` | 2 | 2 | 100.0% |
| `json_tokener_get_error` | 1 | 0 | - |
| `json_tokener_get_parse_end` | 1 | 1 | 0.0% |
| `json_tokener_locale_fini` | 1 | 1 | 0.0% |
| `json_tokener_set_flags` | 1 | 1 | 100.0% |

## `json_tokener_parse_ex` by state (weakest first)

| State | Judged | Survived | Score |
|---|---|---|---|
| escape_unicode_need_escape | 6 | 2 | 66.7% |
| comment | 3 | 1 | 66.7% |
| comment_end | 3 | 1 | 66.7% |
| eatws | 4 | 1 | 75.0% |
| (setup) | 9 | 2 | 77.8% |
| array_sep | 5 | 1 | 80.0% |
| comment_eol | 5 | 1 | 80.0% |
| array | 6 | 1 | 83.3% |
| escape_unicode_need_u | 6 | 1 | 83.3% |
| inf | 9 | 1 | 88.9% |
| null | 16 | 1 | 93.8% |
| number | 85 | 5 | 94.1% |
| escape_unicode | 42 | 2 | 95.2% |
| boolean | 19 | 0 | 100.0% |
| start | 16 | 0 | 100.0% |
| string_escape | 13 | 0 | 100.0% |
| object_field | 12 | 0 | 100.0% |
| string | 11 | 0 | 100.0% |
| (out) | 10 | 0 | 100.0% |
| object_field_start_after_sep | 7 | 0 | 100.0% |
| comment_start | 4 | 0 | 100.0% |
| finish | 4 | 0 | 100.0% |
| object_sep | 4 | 0 | 100.0% |
| object_value | 4 | 0 | 100.0% |
| array_add | 3 | 0 | 100.0% |
| object_value_add | 3 | 0 | 100.0% |
| object_field_end | 1 | 0 | 100.0% |

## Survivors (23)

| Mutant | Line | Where | Before | After |
|---|---|---|---|---|
| m0081 (ROR) | 253 | json_tokener_parse_verbose | `if (obj != NULL)` | `if (obj == NULL)` |
| m0104 (CRP) | 360 | (setup) | `if (c_numeric_locale == (locale_t)0)` | `if (c_numeric_locale == (locale_t)1)` |
| m0105 (SDL) | 362 | (setup) | `tok->err = json_tokener_error_memory;` | `;` |
| m0123 (CRP) | 402 | eatws | `printbuf_memappend_checked(tok->pb, &c, 1);` | `printbuf_memappend_checked(tok->pb, &c, 0);` |
| m0187 (ROR) | 530 | inf | `if (printbuf_length(tok->pb) > 0 && *(tok->pb->buf) == '-')` | `if (printbuf_length(tok->pb) >= 0 && *(tok->pb->buf) == '-')` |
| m0217 (SDL) | 558 | null | `current = NULL;` | `;` |
| m0255 (SDL) | 620 | comment | `printbuf_memappend_checked(tok->pb, case_start, 1 + str - case_start);` | `;` |
| m0267 (SDL) | 638 | comment_eol | `printbuf_memappend_checked(tok->pb, case_start, str - case_start);` | `;` |
| m0272 (SDL) | 645 | comment_end | `printbuf_memappend_checked(tok->pb, &c, 1);` | `;` |
| m0398 (ROR) | 838 | escape_unicode | `else if (tok->ucs_char < 0x110000)` | `else if (tok->ucs_char <= 0x110000)` |
| m0422 (SDL) | 850 | escape_unicode | `printbuf_memappend_checked(tok->pb, (char *)utf8_replacement_char, 3);` | `;` |
| m0434 (CRP) | 867 | escape_unicode_need_escape | `tok->ucs_char = 0;` | `tok->ucs_char = 1;` |
| m0435 (SDL) | 868 | escape_unicode_need_escape | `tok->st_pos = 0;` | `;` |
| m0448 (SDL) | 886 | escape_unicode_need_u | `tok->ucs_char = 0;` | `;` |
| m0504 (ROR) | 953 | number | `if (printbuf_length(tok->pb) > 0)` | `if (printbuf_length(tok->pb) >= 0)` |
| m0505 (CRP) | 953 | number | `if (printbuf_length(tok->pb) > 0)` | `if (printbuf_length(tok->pb) > 1)` |
| m0579 (ROR) | 1028 | number | `if (case_len > 0)` | `if (case_len >= 0)` |
| m0599 (ROR) | 1059 | number | `if (*num >= '0' && *num <= '9')` | `if (*num > '0' && *num <= '9')` |
| m0601 (ROR) | 1059 | number | `if (*num >= '0' && *num <= '9')` | `if (*num >= '0' && *num < '9')` |
| m0719 (CRP) | 1201 | array | `json_object_array_shrink(current, 0);` | `json_object_array_shrink(current, 1);` |
| m0745 (SDL) | 1241 | array_sep | `json_object_array_shrink(current, 0);` | `;` |
| m0935 (SDL) | 1510 | json_tokener_get_parse_end | `assert(tok->char_offset >= 0); /* Drop this line when char_offset becomes a size_t */` | `; /* Drop this line when char_offset becomes a size_t */` |
| m0950 (CRP) | 1552 | json_tokener_locale_fini | `c_numeric_locale = (locale_t)0;` | `c_numeric_locale = (locale_t)1;` |
