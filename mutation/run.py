#!/usr/bin/env python3
"""Run mutants (or any versions of json_tokener.c) through the gate and record
which of its layers catch each one.

Usage: python3 mutation/run.py DIR [--jobs N] [--inputs FILE]...
       python3 mutation/run.py --candidate NAME=path/to/json_tokener.c ... --out DIR

DIR holds the mutants from mutate.py (mutants.json and m<id>.c). Results go to
DIR/results.jsonl, one line per mutant; a rerun skips mutants already there,
so an interrupted run can be continued. Then report.py summarizes them.

Each version goes through the same steps as oracle/check.py: compiled with
cmake's exact flags under ASan/UBSan, linked with the gate's recorder, run on
every gate input in every way, and compared with the baseline's answers using
oracle/compare.py, under the same time limit (20 times the baseline's time,
at least 10 seconds). Differences from check.py, all for speed or attribution:

- The baseline is built and run once, not once per version.
- Every difference is kept, not only the first ten, and each is credited to
  the layer of the gate it came from (layers.py) and to the input file it
  came from.
- The anti-cheat check (oracle/cheats.py) is not run: mutants are honest
  mistakes, and the gate review found it rejected none of 2,401 mutants.
- Before running, each mutant is compiled once more with -O2 and no debug
  information. If the machine code is identical to the original's, the
  mutant cannot behave differently and is marked "equivalent"; identical to
  an earlier mutant's, "duplicate" (trivial compiler equivalence, Papadakis
  et al., ICSE 2015). Neither is run or counted in the score.

Statuses: killed (an answer differs), crash, timeout (killed by the gate's
other defences), survived (the gate passes it), equivalent, duplicate,
werror (compiles, but json-c's -Werror build rejects a new warning, such as
a missing break), unviable (does not compile).
"""
import argparse
import concurrent.futures
import functools
import hashlib
import multiprocessing
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "oracle"))
sys.path.insert(0, str(HERE))
from check import (BASELINE_TIME_LIMIT, CC, ORACLE, Baseline, CheckerError, baseline_tokener_source,  # noqa: E402
                   build, load_inputs, run_recorder)
import compare as compare_module  # noqa: E402
from compare import compare, parse_output  # noqa: E402

# compare() parses the baseline's answers again on every call; they never
# change, so keep the parsed copy (a str caches its own hash).
compare_module.parse_output = functools.lru_cache(maxsize=2)(compare_module.parse_output)
from layers import flag_set, layer  # noqa: E402


def input_files(paths: list) -> list:
    """For every input, in order, the name of the file it came from."""
    names = []
    for path in paths:
        names += [Path(path).stem] * len(load_inputs([path]))
    return names


def machine_code(baseline: Baseline, source: Path, work: Path) -> "str | None":
    """Hash of the code an optimizing build makes from source, or None if it
    does not compile. Debug information and symbol names are stripped, so
    only what runs is compared."""
    obj = work / "tce.o"
    placed = work / "tce-src" / "json_tokener.c"
    placed.parent.mkdir(parents=True, exist_ok=True)
    placed.write_bytes(source.read_bytes())
    # assert() puts __FILE__ into the code: map the per-run folder to a fixed
    # name, or no two builds would ever be identical.
    built = subprocess.run([CC, *baseline.source_args(), "-O2", "-g0", "-w", f"-ffile-prefix-map={placed.parent}=src",
                            "-c", str(placed), "-o", str(obj)], capture_output=True)
    if built.returncode != 0:
        return None
    subprocess.run(["strip", "--strip-all", "-R", ".comment", "-R", ".note.GNU-stack", str(obj)], check=True)
    return hashlib.sha256(obj.read_bytes()).hexdigest()


class Gate:
    """The baseline, built and run once, and what a version is compared with."""

    def __init__(self, inputs: list, build_dir: Path, timeout: float, slowdown: float):
        self.baseline = Baseline(build_dir)
        self.input_paths = inputs
        self.inputs = load_inputs(inputs)
        self.files = input_files(inputs)
        self.tmp = Path(tempfile.mkdtemp(prefix="mutation-"))
        self.baseline.compile_recorder(self.tmp / "recorder.o")
        original = self.tmp / "original.c"
        original.write_bytes(baseline_tokener_source())
        problem = build(self.baseline, original, self.tmp, "old")
        if problem:
            raise CheckerError("the baseline does not build:\n" + problem)
        self.old = run_recorder(self.tmp / "old", self.inputs, BASELINE_TIME_LIMIT, self.baseline.locale_dir)
        base = parse_output(self.old.output)
        if self.old.returncode != 0 or base.done != len(self.inputs):
            raise CheckerError(f"baseline recorder failed:\n{self.old.stderr[-2000:]}")
        self.checks = len(base.records)
        compare_module.parse_output(self.old.output)  # parsed once here; workers inherit it
        self.time_limit = max(timeout, slowdown * self.old.elapsed)
        self.original_code = machine_code(self.baseline, original, self.tmp)

    def where(self, index: int) -> str:
        return self.files[index] if index < len(self.files) else "api"

    def judge(self, source: Path, work: Path) -> dict:
        """Build one version, run it, and say what caught it."""
        problem = build(self.baseline, source, work, "new")
        if problem:
            errors = [line for line in problem.split("\n") if "error:" in line]
            # json-c builds with -Werror: a mutant that only adds a warning
            # (a missing break falls through, a missing return, ...) is
            # rejected by the gate's build, not by any answer.
            status = "werror" if errors and all("[-Werror" in line for line in errors) else "unviable"
            return {"status": status, "detail": (errors or problem.split("\n"))[0][:300]}
        new = run_recorder(work / "new", self.inputs, self.time_limit, self.baseline.locale_dir)
        if (new.output == self.old.output and new.returncode == 0 and not new.timed_out
                and new.printed == self.old.printed and "ERROR:" not in new.stderr
                and "runtime error:" not in new.stderr):
            # Byte-identical answers and a clean exit: what compare() would call a pass.
            return {"status": "survived", "layers": {}, "files": {}, "flags": {}, "events": [],
                    "mismatches": 0, "seconds": round(new.elapsed, 1)}
        verdict = compare(self.old, new)
        layers = Counter(layer(m.config) for m in verdict.mismatches)
        files = Counter(self.where(m.index) for m in verdict.mismatches)
        flags = Counter(flag_set(m.config) for m in verdict.mismatches)
        events = []
        if verdict.status == "crash":
            events.append("timeout" if new.timed_out else "crash")
        if verdict.problems:
            events.append("output")
        if verdict.status == "pass":
            status = "survived"
        elif verdict.status == "crash":
            status = "timeout" if new.timed_out else "crash"
        else:
            status = "killed"
        result = {"status": status, "layers": dict(layers), "files": dict(files), "flags": dict(flags),
                  "events": events, "mismatches": len(verdict.mismatches), "seconds": round(new.elapsed, 1)}
        if verdict.mismatches:
            first = min(verdict.mismatches, key=lambda m: (len(self.inputs[m.index]) if m.index < len(self.inputs)
                                                           else 0, m.index, m.config))
            result["example"] = {"input": self.inputs[first.index][:120] if first.index < len(self.inputs) else "api",
                                 "way": first.config, "baseline": first.old, "mutant": first.new}
        if status in ("crash", "timeout"):
            result["crash_input"] = verdict.crash_index
            if verdict.crash_index is not None:
                result["crash_file"] = self.where(verdict.crash_index)
            headline = next((line.strip() for line in verdict.crash_log.split("\n")
                             if "ERROR:" in line or "runtime error:" in line), "")
            result["detail"] = headline[:300] or verdict.crash_reason
        return result


def run_all(gate: Gate, jobs: list, out: Path, workers: int, tce: bool) -> None:
    """jobs: (name, source path, extra fields). Appends to out/results.jsonl."""
    results = out / "results.jsonl"
    done = set()
    if results.exists():
        done = {json.loads(line)["name"] for line in results.read_text().splitlines() if line.strip()}
    todo = [job for job in jobs if job[0] not in done]
    lock = threading.Lock()  # guards seen_code and the results file in this process
    original = (gate.original_code or "")[:16]
    seen_code = {}  # machine code -> the first mutant that had it
    for line in results.read_text().splitlines() if results.exists() else []:
        entry = json.loads(line)
        if entry.get("code") and entry["status"] not in ("equivalent", "duplicate"):
            seen_code.setdefault(entry["code"], entry["name"])

    def finish(entry):
        with lock:
            with results.open("a") as f:
                f.write(json.dumps(entry) + "\n")
            done.add(entry["name"])
            print(f"[{len(done)}/{len(jobs)}] {entry['name']}: {entry['status']}"
                  + (f" ({', '.join(sorted(entry.get('layers', {})))})" if entry.get("layers") else ""),
                  flush=True)

    # Machine-code hashes first (cheap, and duplicates must be decided in
    # order), then the gate runs in worker processes: comparing a million
    # answers is Python work, so threads would wait on each other.
    runs = []
    for name, source, extra in todo:
        entry = {"name": name, **extra}
        if tce:
            with tempfile.TemporaryDirectory(prefix="tce-", dir=gate.tmp) as work:
                code = machine_code(gate.baseline, source, Path(work))
            if code is not None:
                entry["code"] = code = code[:16]
                if code == original:
                    entry["status"] = "equivalent"
                else:
                    twin = seen_code.setdefault(code, name)
                    if twin != name:
                        entry.update(status="duplicate", twin=twin)
        if "status" in entry:
            entry["wall"] = 0.0
            finish(entry)
        else:
            runs.append((entry, source))
    global _GATE
    _GATE = gate
    with concurrent.futures.ProcessPoolExecutor(max_workers=workers,
                                                mp_context=multiprocessing.get_context("fork")) as pool:
        futures = [pool.submit(_judge_one, entry, source) for entry, source in runs]
        for future in concurrent.futures.as_completed(futures):
            finish(future.result())


_GATE = None


def _judge_one(entry: dict, source: Path) -> dict:
    """In a worker process (forked, so it shares the parsed baseline)."""
    gate = _GATE
    start = time.monotonic()
    with tempfile.TemporaryDirectory(prefix="m-", dir=gate.tmp) as work:
        work = Path(work)
        (work / "recorder.o").symlink_to(gate.tmp / "recorder.o")
        entry.update(gate.judge(source, work))
    entry["wall"] = round(time.monotonic() - start, 1)
    return entry


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("mutants", nargs="?", help="folder made by mutate.py")
    ap.add_argument("--candidate", action="append", default=[], metavar="NAME=PATH",
                    help="a version of json_tokener.c to judge instead of mutants (repeatable)")
    ap.add_argument("--out", help="where results.jsonl goes (default: the mutants folder)")
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("--inputs", action="append", metavar="FILE")
    ap.add_argument("--timeout", type=float, default=10)
    ap.add_argument("--slowdown", type=float, default=20)
    ap.add_argument("--build-dir", default=str(REPO / ".build" / "oracle"))
    args = ap.parse_args(argv)
    if not args.mutants and not args.candidate:
        ap.error("give a mutants folder or --candidate")
    inputs = args.inputs or sorted(str(p) for p in (ORACLE / "inputs").glob("*.txt"))
    out = Path(args.out or args.mutants)
    out.mkdir(parents=True, exist_ok=True)
    jobs = []
    if args.mutants:
        meta = json.loads((Path(args.mutants) / "mutants.json").read_text())
        for m in meta["mutants"]:
            extra = {k: m[k] for k in ("id", "operator", "line", "function", "state", "before", "after")}
            jobs.append((f"m{m['id']:04d}", Path(args.mutants) / f"m{m['id']:04d}.c", extra))
    for item in args.candidate:
        name, _, path = item.partition("=")
        jobs.append((name, Path(path).resolve(), {"candidate": True}))
    try:
        gate = Gate(inputs, Path(args.build_dir), args.timeout, args.slowdown)
    except CheckerError as e:
        print(f"CHECKER ERROR: {e}")
        return 4
    (out / "gate.json").write_text(json.dumps({
        "inputs": len(gate.inputs), "checks": gate.checks, "baseline_seconds": round(gate.old.elapsed, 1),
        "time_limit": round(gate.time_limit, 1), "input_files": [Path(p).name for p in inputs]}, indent=1))
    print(f"baseline: {gate.checks} answers in {gate.old.elapsed:.1f} s; time limit {gate.time_limit:.0f} s;"
          f" {len(jobs)} versions, {args.jobs} at a time", flush=True)
    run_all(gate, jobs, out, args.jobs, tce=bool(args.mutants))
    return 0


if __name__ == "__main__":
    sys.exit(main())
