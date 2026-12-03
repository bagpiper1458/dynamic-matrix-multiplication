# Preallocated evaluation and memory budgets

This supplementary experiment retains the existing C++ algorithms and historical
`shared-gh/results` unchanged. It compares Brute force, Expanded iterative,
Compact iterative, Expanded recursive and Compact recursive.

Read the [Chinese results and interpretation](results-2026-11-30/REPORT.md), or open
the [local HTML report](results-2026-11-30/index.html). Figures are available as
PNG and SVG. The main examples are general circulant matrices; all three matrix
kinds and every power of two from 1 through 1024 are included in the raw data.

## Measurement boundary

`compare.cpp` prepares coefficients, output, and workspaces before timing. It
calls the unchanged `*_into` APIs through `kernels.cpp`, a separate translation
unit, with LTO disabled. Correctness checks and output checksums run outside the
timer. Valid-input size/alias checks, function calls, loop control and selecting
the next of 16 input vectors remain part of evaluation time.

An empty-call control indicates harness overhead; it is not subtracted. Each
variant is calibrated before sampling, then uses a fixed number of complete
16-input cycles. Eleven batches are reported as median and P25/P75 of **batch
averages**, not per-call latency percentiles. Method order is shuffled each round.
Normal compiler vectorization remains enabled for every method.

`memory.cpp` is a separate executable using the existing C++ new/delete payload
tracker. It verifies zero allocations and zero extra heap payload during reuse.
It reports retained buffer capacities, prepare peaks, number of retained heap
blocks, and owner-object sizes. The coefficient vector object is already inside
`sizeof(SharedPlan)` and is not counted twice. Allocator headers/rounding, original
matrix and input storage, caller stack and OS memory are not included in payload.

The 2026-12-03 portability fix separates vector capacity from the bytes requested
from `operator new`: MSVC's standard library can overallocate large vectors for
alignment. The profiler calibrates same-capacity byte vectors outside measured
phases and appends `*_requested_bytes` and `vector_allocator_extra_bytes` columns.
These expose standard-library allocation padding, not the underlying malloc
header, fragmentation or process RSS. Zero-allocation assertions remain strict.
Preparation/cold peaks are operator-new request peaks; coefficient/output/workspace
and retained payload columns are usable byte-vector capacities.

The saved 2026-11-30 data is unchanged and came from Zig/Clang with libc++, where
these sizes agreed. Exact measured versions of subsequently changed files are
preserved under `results-2026-11-30/source-snapshots`; their hashes are checked
against the original manifests. This keeps historical evidence verifiable while
allowing the portable profiler to evolve. See Microsoft's
[allocator implementation](https://github.com/microsoft/STL/blob/main/stl/inc/xmemory)
for the distinction between requested size and vector capacity.

## Stack scope

`stack_report.py` audits the Windows x64 Clang `.su` report against generated
assembly prologues and calls. It follows the deepest **simultaneously live**
recursive path, not the total number of calls. Recursion stops at the fused 2×2
kernel. It includes saved registers, static frames and return addresses, but does
not add callee home space twice. It handles the Brute circulant wrapper's tail call.

This is a static estimate of this build, not a runtime high-water measurement.
The iterative paths call external `memmove`; its stack is explicitly left as an
unknown term. Caller frames and objects, exceptions, interrupts and OS/RTOS stacks
are excluded. These estimates must be recomputed for an actual firmware target.
Both `.su` and assembly evidence are retained, with hashes in the metadata.

## Reproduce this Windows experiment

From the repository root, with the existing Zig 0.13.0 compiler and Python:

```powershell
./experiments/reuse-budget/build.ps1
python experiments/reuse-budget/run.py --output build/reuse-budget-run2
python experiments/reuse-budget/stack_report.py --results build/reuse-budget-run2
python experiments/reuse-budget/report.py --results build/reuse-budget-run2
```

The runner refuses an existing output directory. `build.ps1` builds the evaluators
once, links the same object into timing and heap executables, and rebuilds the
existing full correctness suite. No network, uploads or Git changes are required.
The timing and heap executables use only C++17; the runner uses Python's standard
library. Graph generation requires Matplotlib (the existing `.tools/plotting`
environment is detected).

`run.py` records the compiler/flags of this specific Zig build. If using another
toolchain, update those fields before collecting a named result. `stack_report.py`
deliberately fails if the expected Windows x64 prologues or recursive call graph
change; do not reuse these stack numbers for another ABI or compiler unchanged.

A CMake project is also supplied for building the two executables with other
toolchains. It does not provide the platform-specific assembly audit. Turn off
IPO/LTO and use a Release build for timing.

## Files

| File | Role |
|---|---|
| `kernels.hpp`, `kernels.cpp` | Out-of-line calls to the existing evaluators |
| `compare.cpp` | Correctness-before-timing and preallocated timing |
| `memory.cpp` | Independent heap and owner-object audit |
| `build.ps1`, `CMakeLists.txt` | Reproducible build entry points |
| `run.py` | Tests, three matrix kinds, hashes and raw CSV |
| `stack_report.py` | Per-frame assembly audit and depth estimates |
| `report.py` | Verified summaries, figures and interpretation |

The original mathematical algorithms in `cpp/packed_matrix.hpp` and
`experiments/shared-gh/shared_matrix.hpp` are unchanged.
