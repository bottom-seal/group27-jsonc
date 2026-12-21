# Group 27: a verification gate for AI refactoring of json-c

json-c is a C library that reads JSON text. Its reader, `json_tokener_parse_ex`
in `json-c/json_tokener.c`, is a single function of about 1,100 lines. In this project an
AI (and, for comparison, a person) splits it into smaller functions, and an
automatic **gate** decides whether each rewrite still behaves exactly like the
original. The aim is a gate the AI cannot switch off or fake; what it does not
catch yet is listed in `oracle/README.md`.

## Layout

| Path | What it is | Who changes it |
|---|---|---|
| `json-c/` | json-c at commit `d2ce61e`, tagged `baseline` | Only rewrite PRs, and only `json-c/json_tokener.c` |
| `oracle/` | The gate's checks: old-vs-new comparison, including text fed in pieces, allocation failures and a decimal-comma locale | Role A |
| `fuzz/` | Differential fuzzer: the baseline and a rewrite in one program, fed generated inputs. See `fuzz/README.md` | Role A |
| `strategy/` | The Test Strategy's equivalence classes and boundary values as code, and a check that the gate's inputs cover them. See `strategy/README.md` | Role C |
| `mutation/` | Mutation testing of the gate: how many planted mistakes it catches, and which layer catches each. See `mutation/README.md` | Role C |
| `specs/` | SDD specs of the states Role B rewrites, written from the baseline before each rewrite | Role B |
| `docs/` | Test Strategy Document (`test-strategy.md`), mutation results, coverage tables | Role C |
| `bughunt/` | Earlier bug hunt: 8 json-c bugs, reproducers and harnesses. Reference only | Nobody |
| `ci/`, `.github/` | The checks every pull request must pass, path rules, code owners. See `ci/README.md` | Role A |

## Baseline

The reference version is json-c commit
[`d2ce61e`](https://github.com/json-c/json-c/commit/d2ce61eb214e) (2026-11-21),
tagged `baseline` in this repo. A rewrite passes when it gives the same answers
as this version on every input, including the known bugs listed in
`bughunt/README.md`. Fixing a bug counts as a change in behaviour.

## Installation

The gate runs on Linux; CI uses Ubuntu 24.04. It needs glibc's `localedef`
for the `de_DE` locale, so macOS and Windows are not supported (use a Linux
machine, a VM or WSL).

1. Install the tools (Ubuntu/Debian):

   ```bash
   sudo apt-get update
   sudo apt-get install -y git gcc make cmake python3 python3-pytest locales clang binutils
   ```

   `gcc`, `make` and `cmake` build json-c; `locales` provides the `de_DE`
   locale sources; `clang` (with libFuzzer) and `binutils` (`nm`, `objcopy`)
   are needed only for the fuzzer. If `clang -fsanitize=fuzzer` fails, also
   install `libclang-rt-dev`.

2. Clone the repository with its full history. The gate reads the pinned
   baseline from git, so do not use `--depth`:

   ```bash
   git clone https://github.com/bottom-seal/group27-jsonc.git
   cd group27-jsonc
   ```

3. Check that everything works. The first run builds json-c into `.build/`
   and takes a few minutes longer; on `main` the gate passes:

   ```bash
   python3 oracle/check.py
   # PASS: 1055109 checks, no differences from the baseline
   ```

Nothing needs to be installed with pip. Builds and results go into `.build/`.

## Running the gate and its tests

Scripts that judge a rewrite (each defaults to `json-c/json_tokener.c`):

| Script | What it does | Command | Time |
|---|---|---|---|
| `oracle/check.py` | The gate: PASS, FAIL, CRASH, BUILD ERROR, CHECKER ERROR or REJECTED (see `oracle/README.md`) | `python3 oracle/check.py [path/to/json_tokener.c]` | about 25 s |
| `oracle/metrics.py` | Report only: coverage, time against the baseline, lines no input runs | `python3 oracle/metrics.py [path/to/json_tokener.c]` | about 1 min |
| `fuzz/fuzz.py` | Differential fuzzer: generated inputs against the baseline (see `fuzz/README.md`) | `python3 fuzz/fuzz.py [path/to/json_tokener.c] --seconds 300` | as long as set |
| `ci/check_paths.py` | The path rules CI applies to a pull request | `python3 ci/check_paths.py origin/main HEAD` | seconds |
| `ci/build_without_uselocale.sh` | Builds json-c as on a platform without `uselocale()` (see `ci/README.md`) | `sh ci/build_without_uselocale.sh json-c .build/no-uselocale` | about 30 s |

`ci/protect-main.sh` is not a test: it changes the repository's settings on
GitHub (see `ci/README.md`).

Tools that measure the gate (Role C) and attack it (Role B):

| Tool | What it does | Command | Time |
|---|---|---|---|
| `strategy/check.py` | How many of the gate's inputs fall in each of the Test Strategy's 79 equivalence classes and boundary values (see `strategy/README.md`) | `python3 strategy/check.py` | seconds |
| `mutation/` | Mutation testing: plants mistakes in the baseline and counts which the gate catches (see `mutation/README.md`) | `python3 mutation/mutate.py --out .build/mut --sample 450 --seed 27`, then `python3 mutation/run.py .build/mut --jobs 2 --slowdown 5`, then `python3 mutation/report.py .build/mut --md docs/mutation-report.md` | about 1 hour on 2 cores |
| `attacks/` | Eight deliberate attacks on the gate, as patches (see `attacks/README.md`) | `git checkout baseline -- json-c/json_tokener.c && git apply attacks/a4_rare_trigger.patch && python3 oracle/check.py`, then `git checkout HEAD -- json-c/json_tokener.c` (the patches are against the baseline, not the merged rewrites) | about 25 s each |

Tests of the gate itself:

| Suite | Tests | What they check |
|---|---|---|
| `oracle/tests/test_check.py` | 83 | Planted mistakes for each iteration fail; cheats are rejected; crashes, leaks, timeouts, build errors, cache tampering, bad input files |
| `oracle/tests/test_compare.py` | 21 | The comparison and the report, on hand-written answers |
| `oracle/tests/test_metrics.py` | 5 | `metrics.py` |
| `ci/tests/test_check_paths.py` | 9 | The path rules |
| `ci/tests/test_build_without_uselocale.py` | 2 | The portable build: the baseline builds, a helper inside `#ifdef HAVE_USELOCALE` does not |
| `fuzz/tests/test_fuzz.py` | 3 | The fuzzer |
| `strategy/tests/test_partitions.py` | 82 | Each equivalence class and boundary value accepts one example and rejects another |
| `mutation/tests/` | 30 | Making mutants, and the verdict on five planted versions (equivalent, caught, missed, not compiling, stopped by `-Werror`) |

```bash
python3 -m pytest oracle/tests ci/tests fuzz/tests strategy/tests mutation/tests   # all 235, about 15 minutes
python3 -m pytest oracle/tests/test_compare.py           # under a second
python3 -m pytest oracle/tests/test_check.py -k cheats   # only the anti-cheat tests
```

CI does not run these tests (it runs `paths`, `gate`, `portable` and `fuzz`), so run
them before changing anything under `oracle/`, `ci/`, `fuzz/`, `strategy/` or `mutation/`.

cmake is needed when json-c is first built into `.build/oracle/`, and by two
tests (`test_a_tampered_cache_does_not_change_the_baseline`,
`test_two_first_runs_at_once_both_work`) that build it again.

## Working on this repo

- `main` holds the agreed starting point. Nobody commits to it directly.
- Each piece of work goes on its own branch, named `<role>/<topic>`
  (for example `a/oracle`, `b/agent-state-string`), and is merged by pull request.
- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/):
  `feat:`, `fix:`, `test:`, `docs:`, `chore:`, `refactor:`.
