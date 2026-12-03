# G/H sharing experiment results

Local run: 2026-11-21 (Asia/Taipei). N=1..1024. Raw sources/data/binary hashes: [metadata.json](metadata.json).

[Design and reproduction](../README.md) · [Full HTML report](report.html) · [All timing summaries](summary.csv) · [Memory counts](memory.csv)

## Findings

- At N=1024, circulant compact coefficient storage falls from 59,049 to 29,525 bytes (50.00% reduction).
- Preparation XORs fall from 173,052 to 85,513; measured preparation median falls from 103.581 to 53.809 us (48.05% reduction).
- Compact live payload falls from 62,117 to 32,593 bytes for recursive evaluation, and from 119,122 to 89,598 bytes for iterative evaluation.
- Compact iterative prepared apply takes 131.245 us versus 108.412 us for baseline (21.06% more time). Fewer stored coefficients do not guarantee faster application.
- Expanded sharing preserves the baseline evaluator: prepared iterative apply takes 108.100 us, while prepare + apply falls from 213.258 to 163.791 us. Compact prepare + apply is 184.436 us.

## N=1024 comparison

Times below are microseconds/call; live payload is bytes. Brute cold = apply (no plan).

### Toeplitz (control)

| Variant | Prepare us | Apply us | Reuse us | Cold us | Coefficients B | Live payload B |
|---|---|---|---|---|---|---|
| brute | — | 211.978 | 211.287 | 211.978 | 0 | 1,024 |
| packed_recursive | 105.395 | 272.422 | 272.494 | 377.934 | 59,049 | 62,117 |
| packed_iterative | 105.395 | 108.595 | 106.333 | 221.291 | 59,049 | 119,122 |
| expanded_recursive | 103.969 | 272.531 | 272.366 | 377.098 | 59,049 | 62,117 |
| expanded_iterative | 103.969 | 108.627 | 106.481 | 221.389 | 59,049 | 119,122 |
| compact_recursive | 104.538 | 272.884 | 272.683 | 376.461 | 59,049 | 62,117 |
| compact_iterative | 104.538 | 108.750 | 106.514 | 217.109 | 59,049 | 119,122 |

### Circulant

| Variant | Prepare us | Apply us | Reuse us | Cold us | Coefficients B | Live payload B |
|---|---|---|---|---|---|---|
| brute | — | 580.923 | 580.466 | 580.923 | 0 | 1,024 |
| packed_recursive | 103.581 | 291.694 | 273.358 | 396.445 | 59,049 | 62,117 |
| packed_iterative | 103.581 | 108.412 | 107.428 | 213.258 | 59,049 | 119,122 |
| expanded_recursive | 54.619 | 287.769 | 274.444 | 345.884 | 59,049 | 62,117 |
| expanded_iterative | 54.619 | 108.100 | 107.277 | 163.791 | 59,049 | 119,122 |
| compact_recursive | 53.809 | 288.789 | 274.430 | 341.416 | 29,525 | 32,593 |
| compact_iterative | 53.809 | 131.245 | 129.912 | 184.436 | 29,525 | 89,598 |

### Unit-sum circulant

| Variant | Prepare us | Apply us | Reuse us | Cold us | Coefficients B | Live payload B |
|---|---|---|---|---|---|---|
| brute | — | 578.898 | 578.358 | 578.898 | 0 | 1,024 |
| packed_recursive | 104.634 | 269.622 | 269.605 | 378.198 | 59,049 | 62,117 |
| packed_iterative | 104.634 | 116.814 | 114.867 | 225.148 | 59,049 | 119,122 |
| expanded_recursive | 55.691 | 269.405 | 268.984 | 328.755 | 59,049 | 62,117 |
| expanded_iterative | 55.691 | 116.689 | 114.428 | 174.248 | 59,049 | 119,122 |
| compact_recursive | 53.861 | 272.125 | 268.575 | 322.525 | 29,525 | 32,593 |
| compact_iterative | 53.861 | 129.252 | 127.358 | 184.102 | 29,525 | 89,598 |

## Charts

![Runtime](runtime.png)

![Memory](memory.png)

![Preparation ablation](preparation.png)

## Method and limits

- Times are medians of batch means, not per-call latency percentiles. P25/P75 in summary.csv and shaded charts describe the nine batch means.
- One fixed random matrix per kind/size, 16 rotating input vectors, 9 repeats x 64 calls, three warmup calls per phase. Phase order is shuffled within each size/repeat. Kinds run sequentially; there is no CPU affinity, frequency lock or isolated host.
- All plans use iterative preparation. Recursive/iterative labels refer only to evaluation. Cold includes plan preparation, one allocation-based application, and destruction; it does not flush CPU caches or represent process startup.
- Prepared apply includes output/workspace allocation, result checksum and destruction. Reuse excludes allocations but includes validation/checksum; preparing the plan is measured separately. Caller inputs are generated outside all timed regions.
- Memory is requested new/delete payload in a separate profiling executable, not RSS or total program memory. Inputs, allocator metadata, stack/recursion frames and object headers are excluded; plan_object_bytes is reported separately. Brute force never allocates the dense NxN matrix.
- G/H sharing reduces coefficient preparation and retained coefficient storage. Vector arithmetic counts stay unchanged. General Toeplitz is a control and uses the original layout without G/H sharing.
- These are local measurements of these implementations, compiler and machine. Runtime gains need not grow monotonically with N, and the experiment does not establish global optimality or a new asymptotic runtime class.

## Validation

```text
PASS: 65536 scalar products; expanded/compact G/H sharing and both evaluators through N=1024; instrumented preparation XORs; full coefficient correspondence; dense oracle through N=32; changing/zero inputs; workspace guards; invalid inputs; 72 shared fixtures
PASS: 231 memory cases; retained/extra/cold peak invariants; all reuse paths allocate zero times
```

All 6,831 saved timing samples are available in raw-toeplitz.csv, raw-circulant.csv and raw-unit-circulant.csv. Source hashes were checked before/after measurement. Figures/tables are generated by report.py.
