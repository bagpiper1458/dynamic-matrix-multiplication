"""Run the isolated sharing experiment; no dependencies beyond Python's stdlib."""
import argparse
import csv
import hashlib
import io
import json
import os
import platform
from pathlib import Path
import subprocess
import time
from datetime import datetime, timezone, timedelta

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SOURCES = [
    "cpp/dynamic_matrix.hpp", "cpp/packed_matrix.hpp", "tools/tracked_heap.hpp", "tools/vector_allocation_probe.hpp",
    "tests/fixtures.txt", *[f"experiments/shared-gh/{name}" for name in (
        "shared_matrix.hpp", "problem.hpp", "test.cpp", "compare.cpp", "memory.cpp", "run.py")],
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "build")
    parser.add_argument("--output", type=Path, default=HERE / "results")
    parser.add_argument("--max-exponent", type=int, default=10, choices=range(11))
    parser.add_argument("--repeats", type=int, default=9)
    parser.add_argument("--iterations", type=int, default=64)
    parser.add_argument("--compiler-driver", default="unspecified; see compare executable compiler log")
    parser.add_argument("--compile-flags", default="unspecified")
    args = parser.parse_args()
    if args.repeats < 1 or args.iterations < 1:
        parser.error("repeats and iterations must be positive")
    args.output.mkdir(parents=True, exist_ok=True)
    suffix = ".exe" if os.name == "nt" else ""
    binaries = {name: (args.bin_dir / f"shared_gh_{name}{suffix}").resolve()
                for name in ("test", "memory", "compare")}
    for binary in binaries.values():
        if not binary.is_file():
            parser.error(f"compile this binary first: {binary}")
    source_hashes = {name: sha(ROOT / name) for name in SOURCES}
    revision = subprocess.run(
        ["git", "-c", f"safe.directory={ROOT.as_posix()}", "rev-parse", "HEAD"],
        cwd=ROOT, capture_output=True, text=True, check=True).stdout.strip()
    metadata = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "report_date_local": datetime.now(timezone(timedelta(hours=8))).date().isoformat(), "timezone": "Asia/Taipei",
        "platform": platform.platform(), "machine": platform.machine(),
        "processor": platform.processor(), "processor_identifier": os.getenv("PROCESSOR_IDENTIFIER"),
        "logical_cpu_count": os.cpu_count(), "python": platform.python_version(),
        "baseline_git_revision": revision,
        "compile_flags": args.compile_flags,
        "compiler_driver_this_run": args.compiler_driver,
        "seed": 20261121, "max_exponent": args.max_exponent,
        "repeats": args.repeats, "iterations_per_sample": args.iterations,
        "vectors_per_size": 16, "matrices_per_kind_and_size": 1,
        "warmup_calls_per_phase": 3, "phase_order": "shuffled each repeat",
        "preparation": "iterative for every plan, including recursive evaluation",
        "timing": "steady_clock; batch average ms/call; counters and heap tracking disabled",
        "input_schedule": "16 rotating vectors; each repeat uses the same vector sequence across phases",
        "memory": "separate process; requested live C++ new/delete payload, not RSS",
        "source_sha256": source_hashes,
        "binary_sha256": {name: sha(path) for name, path in binaries.items()},
        "commands": [], "logs": {},
    }

    def run(name, arguments):
        command = [str(binaries[name]), *map(str, arguments)]
        start = time.perf_counter()
        result = subprocess.run(command, cwd=ROOT, text=True, capture_output=True, check=True)
        metadata["commands"].append({"binary": f"shared_gh_{name}{suffix}",
                                     "arguments": list(map(str, arguments)),
                                     "elapsed_seconds": time.perf_counter() - start})
        return result

    test = run("test", ["tests/fixtures.txt"])
    metadata["logs"]["test"] = test.stdout + test.stderr
    print(test.stdout.strip(), flush=True)
    memory = run("memory", [])
    (args.output / "memory.csv").write_text(memory.stdout, encoding="utf-8")
    metadata["logs"]["memory"] = memory.stderr
    print(memory.stderr.strip(), flush=True)
    for kind in ("toeplitz", "circulant", "unit-circulant"):
        print(f"Timing {kind}: N=1..{1 << args.max_exponent}, {args.repeats} x {args.iterations} calls per phase", flush=True)
        result = run("compare", [args.max_exponent, args.repeats, args.iterations, kind])
        rows = list(csv.DictReader(io.StringIO(result.stdout)))
        expected = (args.max_exponent + 1) * args.repeats * 23
        assert len(rows) == expected
        keys = {(row["N"], row["kind"], row["repeat"], row["phase"]) for row in rows}
        assert len(keys) == expected
        assert all(float(row["ms_per_call"]) > 0 for row in rows)
        (args.output / f"raw-{kind}.csv").write_text(result.stdout, encoding="utf-8")
        metadata["logs"][kind] = result.stderr
        print(f"Saved {len(rows)} timing samples for {kind}", flush=True)
    assert source_hashes == {name: sha(ROOT / name) for name in SOURCES}, "sources changed during measurements"
    metadata["source_hashes_unchanged_during_run"] = True
    metadata["finished_utc"] = datetime.now(timezone.utc).isoformat()
    raw_files = [args.output / "memory.csv", *sorted(args.output.glob("raw-*.csv"))]
    metadata["data_sha256"] = {path.name: sha(path) for path in raw_files}
    (args.output / "metadata.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    print(f"Finished: {args.output}", flush=True)


if __name__ == "__main__":
    main()
