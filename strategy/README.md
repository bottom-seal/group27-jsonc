# strategy: the Test Strategy as code

`docs/test-strategy.md` describes how the gate's inputs are designed:
equivalence classes (EP), boundary values (BVA), risks and test case design.
This folder states the classes and boundaries precisely and checks that the
gate's inputs cover every one of them.

```bash
python3 strategy/check.py                                # table on stdout
python3 strategy/check.py --md docs/strategy-coverage.md # the table in the docs
python3 strategy/check.py --fail-on-gaps                 # exit 1 if a class has no input
```

- `partitions.py`: 79 classes, each a function of the decoded input text
  (21 valid classes EP-V, 24 invalid classes EP-I, 34 boundary values BVA).
  A small lexer that follows json-c's lenient grammar (single-quoted strings,
  comments) finds the strings, numbers, words and nesting depth they look at.
- `check.py`: counts the gate's inputs (`oracle/inputs/*.txt`, read with the
  gate's own reader) in each class, names the file they come from and the
  shortest one, and lists the gaps.

The other dimension of the strategy, the ways the tokener is called (in
pieces, under each flag set, with allocations failing, ...), needs no inputs
of its own: the recorder applies every way to every input.

When the check first ran, five boundary values had no input: nesting 62, 63
and 64 for `json_tokener_new_ex(64)`, INT64_MIN − 1 and UINT64_MAX.
`oracle/inputs/strategy.txt` adds them.

## Tests

```bash
python3 -m pytest strategy/tests     # a few seconds
```

Every class has one input it must take and one it must not
(`tests/test_partitions.py`), so a class that matches everything or nothing
fails. One of these tests caught a bug in the classes themselves: the `/` that
closes `/**/` was counted as a lone slash.
