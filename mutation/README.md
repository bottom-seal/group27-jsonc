# mutation: how good is the gate?

The gate (`oracle/`) says PASS or FAIL for a rewrite. Mutation testing measures
how much a PASS is worth: plant one small mistake at a time in the baseline
`json_tokener.c` (a *mutant*), run each through the gate, and count how many
the gate catches. It also says which layer of the gate caught each one, which
is the project's "how many errors does each test catch" statistic. Results and
what they mean: `docs/mutation-results.md`.

```bash
python3 mutation/mutate.py --out .build/mut --sample 450 --seed 27   # make mutants
python3 mutation/run.py .build/mut --jobs 2 --slowdown 5               # about 1 hour on 2 cores
python3 mutation/report.py .build/mut --md docs/mutation-results.md --json .build/mut/summary.json
```

Needs what `oracle/check.py` needs, plus `strip`. Use about 3 GB of memory per
job: a few mutants allocate without limit until the kernel stops them.

## Making mutants (`mutate.py`)

One change per mutant, only in C code: never in comments, strings, character
literals or `#` lines, and every mutant keeps the original line numbers.

| Operator | Change |
|---|---|
| ROR | `==` ↔ `!=`, `<` → `<=`, `<=` → `<`, `>` → `>=`, `>=` → `>` |
| LCR | `&&` ↔ `\|\|` |
| AOR | binary `+` ↔ `-`, `++` ↔ `--` |
| UOD | delete a `!` |
| CRP | integer constant 0 → 1, 1 → 0, n → n + 1 |
| SDL | delete one statement: `break;`, `continue;`, `goto`, `return`, an assignment or a call |

These are Offutt's selective operators (ROR, LCR, AOR, UOD) plus constant
replacement and statement deletion, the classes the literature finds most
useful for C. The baseline gives 950 mutants. `--sample N --seed S` draws N of
them at random, each operator in proportion to its share, so the same command
always gives the same mutants.

## Running them (`run.py`)

The same steps as `oracle/check.py` (cmake's flags, ASan/UBSan, the gate's
recorder, `oracle/compare.py`), with three differences for speed and
attribution:

- The baseline is built and run once; mutants run in parallel worker processes.
- Every difference is kept and credited to a **layer** (`layers.py`) and an
  input file, not only the first ten.
- Before running, each mutant is compiled with `-O2 -g0`. Identical machine
  code to the original means it cannot behave differently (**equivalent**);
  identical to an earlier mutant, **duplicate** (trivial compiler
  equivalence, Papadakis et al., ICSE 2015). Neither is counted.

The anti-cheat check is skipped: mutants are honest mistakes. `--slowdown`
defaults to the gate's 20; the campaign used 5 to save time on endless loops
(every timeout was confirmed against the gate's own limit, see the results).

| Status | Meaning | In the score |
|---|---|---|
| killed | an answer differs from the baseline's | caught |
| crash | crashed, or ASan/UBSan/LSan reported an error | caught |
| timeout | past the time limit | caught |
| survived | the gate passes it | not caught |
| werror | compiles, but json-c's `-Werror` build rejects a new warning | left out |
| unviable | does not compile | left out |
| equivalent / duplicate | same machine code as the original / an earlier mutant | left out |

Results go to `DIR/results.jsonl`; a rerun skips what is already there.

`run.py --candidate NAME=path/to/json_tokener.c --out DIR` judges any version
the same way, for example each commit of a Role B rewrite: the report then
shows which layer caught each failed attempt.

## Layers

| Layer | Ways of calling (recorder.c) |
|---|---|
| one-call | `oneshot`, `noterm`, `minus1` under 8 flag sets; `parse`, `verbose`, `depth<n>`; API edge cases |
| reset | `reuse`, `afterreset/*` |
| pieces | `bytewise*`, `split<k>*` |
| documents | `stream<d>`, `turns-with-*`, `two/*` |
| memory | `oom<k>`, `oomb<k>`, `oomv<k>`, `api/oomnew<k>` |
| locale | `de_DE*` |

## Tests

```bash
python3 -m pytest mutation/tests     # about a minute
```

`test_mutate.py` checks each operator on a small C file (and that comments,
strings and `#` lines are never touched), the sampling, the state map of the
baseline, the layer of every way, and the report's arithmetic. `test_run.py`
runs `run.py` on five planted versions: one equivalent, one killed, one that
survives, one that does not compile and one rejected by `-Werror`.
