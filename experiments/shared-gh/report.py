"""Generate reproducible tables and static charts from the saved G/H experiment."""
import argparse
import base64
import csv
import hashlib
import html
import json
import math
from pathlib import Path
import statistics
import sys
from collections import defaultdict

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
KINDS = ("toeplitz", "circulant", "unit-circulant")
KIND_LABELS = ("Toeplitz (control)", "Circulant", "Unit-sum circulant")
VARIANTS = ("brute", "packed_recursive", "packed_iterative", "expanded_recursive",
            "expanded_iterative", "compact_recursive", "compact_iterative")
LINES = (
    ("brute", "Brute force", "#64748b", "-"),
    ("packed_recursive", "Baseline recursive", "#f59e0b", "--"),
    ("packed_iterative", "Baseline iterative", "#2563eb", "--"),
    ("compact_recursive", "Shared compact recursive", "#15803d", "-"),
    ("compact_iterative", "Shared compact iterative", "#dc2626", "-"),
)


def percentile(values, fraction):
    values = sorted(values)
    position = (len(values) - 1) * fraction
    low, high = math.floor(position), math.ceil(position)
    return values[low] + (values[high] - values[low]) * (position - low)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=HERE / "results")
    args = parser.parse_args()
    folder = args.results
    metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    for name, expected in metadata["data_sha256"].items():
        assert hashlib.sha256((folder / name).read_bytes()).hexdigest() == expected, name
    grouped = defaultdict(list)
    for kind in KINDS:
        with (folder / f"raw-{kind}.csv").open() as source:
            for row in csv.DictReader(source):
                grouped[(kind, int(row["N"]), row["phase"])].append(float(row["ms_per_call"]))
    summary = {key: {"median_ms": statistics.median(values),
                     "p25_ms": percentile(values, .25), "p75_ms": percentile(values, .75),
                     "min_ms": min(values), "max_ms": max(values), "samples": len(values)}
               for key, values in grouped.items()}
    assert all(row["samples"] == metadata["repeats"] for row in summary.values())
    with (folder / "summary.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=["kind", "N", "phase", "median_ms", "p25_ms", "p75_ms", "min_ms", "max_ms", "samples"])
        writer.writeheader()
        for (kind, n, phase), values in sorted(summary.items()):
            writer.writerow({"kind": kind, "N": n, "phase": phase, **values})
    with (folder / "memory.csv").open() as source:
        memory = {(row["kind"], int(row["N"]), row["variant"]):
                  {k: int(v) for k, v in row.items() if k not in ("kind", "variant")}
                  for row in csv.DictReader(source)}
    sizes = [2**i for i in range(metadata["max_exponent"] + 1)]
    n = sizes[-1]

    # Matplotlib is the only reporting dependency. Use an installed copy or the
    # repository-local plotting environment; measurement itself uses the stdlib.
    local_plotting = ROOT / ".tools" / "plotting"
    if local_plotting.is_dir():
        sys.path.insert(0, str(local_plotting))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False})

    def axis_style(ax, ylabel):
        ax.set_xscale("log", base=2)
        ax.set_yscale("log")
        ax.set_xticks([x for x in (1, 4, 16, 64, 256, 1024) if x <= n])
        ax.set_xticklabels([str(x) for x in (1, 4, 16, 64, 256, 1024) if x <= n])
        ax.set_xlabel("Matrix dimension N")
        ax.set_ylabel(ylabel)
        ax.grid(alpha=.2, which="major")

    def timing_line(ax, kind, phase, label, color, style):
        data = [summary[(kind, size, phase)] for size in sizes]
        ax.plot(sizes, [row["median_ms"] * 1000 for row in data], label=label,
                color=color, linestyle=style, linewidth=1.8)
        ax.fill_between(sizes, [row["p25_ms"] * 1000 for row in data],
                        [row["p75_ms"] * 1000 for row in data], color=color, alpha=.10)

    def save(fig, name):
        fig.savefig(folder / f"{name}.png", dpi=150, facecolor="white")
        fig.savefig(folder / f"{name}.svg", facecolor="white")
        plt.close(fig)

    fig, axes = plt.subplots(3, 3, figsize=(16, 11.8))
    for row, (scenario, title) in enumerate((("apply", "Prepared / allocating"),
                                           ("cold", "Prepare + one apply"),
                                           ("reuse", "Prepared / reused buffers"))):
        for col, (kind, kind_title) in enumerate(zip(KINDS, KIND_LABELS)):
            ax = axes[row, col]
            for variant, label, color, style in LINES:
                phase = "brute_apply" if variant == "brute" and scenario == "cold" else f"{variant}_{scenario}"
                timing_line(ax, kind, phase, label, color, style)
            axis_style(ax, "Microseconds / call (log scale)")
            ax.set_title(f"{kind_title}\n{title}", fontsize=11)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(.5, .957), frameon=False)
    fig.suptitle("G/H coefficient sharing: runtime comparison", fontsize=18, y=.995)
    fig.text(.5, .012, f"Lower is better. Median of {metadata['repeats']} batch averages; each batch = {metadata['iterations_per_sample']} calls. Shading = P25-P75. All plans prepared iteratively.", ha="center")
    fig.tight_layout(rect=(0, .035, 1, .91), h_pad=2.1)
    save(fig, "runtime")

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    for ax, kind, title in zip(axes, KINDS, KIND_LABELS):
        for variant, label, color, style in LINES:
            ax.plot(sizes, [memory[(kind, size, variant)]["steady_heap_bytes"] for size in sizes],
                    label=label, color=color, linestyle=style, linewidth=1.8)
        axis_style(ax, "Requested heap bytes (log scale)")
        ax.set_title(title)
    fig.legend(handles, labels, loc="upper center", ncol=3, bbox_to_anchor=(.5, .93), frameon=False)
    fig.suptitle("Live payload = retained coefficients + output + workspace", fontsize=17, y=.998)
    fig.text(.5, .015, "Separate allocation profiler. Excludes matrix/vector inputs, stack, allocator metadata and process RSS. Brute force generates entries on demand.", ha="center", fontsize=10)
    fig.tight_layout(rect=(0, .06, 1, .81))
    save(fig, "memory")

    fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
    modes = (("packed", "Baseline full", "#2563eb", "--"),
             ("expanded", "Shared, expanded storage", "#9333ea", "-"),
             ("compact", "Shared, compact storage", "#15803d", "-"))
    for ax, kind, title in zip(axes, KINDS, KIND_LABELS):
        for mode, label, color, style in modes:
            timing_line(ax, kind, f"{mode}_prepare", label, color, style)
        axis_style(ax, "Preparation microseconds (log scale)")
        ax.set_title(title)
    handles2, labels2 = axes[0].get_legend_handles_labels()
    fig.legend(handles2, labels2, loc="upper center", ncol=3, bbox_to_anchor=(.5, .92), frameon=False)
    fig.suptitle("Ablation: share computation, then share storage", fontsize=17, y=.998)
    fig.text(.5, .015, "Expanded uses the original full-layout evaluator. Compact also changes coefficient access. Toeplitz has no structural G/H sharing.", ha="center", fontsize=10)
    fig.tight_layout(rect=(0, .06, 1, .81))
    save(fig, "preparation")

    def value(kind, phase):
        return summary[(kind, n, phase)]["median_ms"] * 1000

    def reduced(before, after):
        return 100 * (1 - after / before)

    baseline = memory[("circulant", n, "packed_recursive")]
    compact = memory[("circulant", n, "compact_recursive")]
    baseline_i = memory[("circulant", n, "packed_iterative")]
    compact_i = memory[("circulant", n, "compact_iterative")]
    finding = [
        f"At N={n}, circulant compact coefficient storage falls from {baseline['coefficient_bytes']:,} to {compact['coefficient_bytes']:,} bytes ({reduced(baseline['coefficient_bytes'], compact['coefficient_bytes']):.2f}% reduction).",
        f"Preparation XORs fall from {baseline['prepare_xors']:,} to {compact['prepare_xors']:,}; measured preparation median falls from {value('circulant', 'packed_prepare'):.3f} to {value('circulant', 'compact_prepare'):.3f} us ({reduced(value('circulant', 'packed_prepare'), value('circulant', 'compact_prepare')):.2f}% reduction).",
        f"Compact live payload falls from {baseline['steady_heap_bytes']:,} to {compact['steady_heap_bytes']:,} bytes for recursive evaluation, and from {baseline_i['steady_heap_bytes']:,} to {compact_i['steady_heap_bytes']:,} bytes for iterative evaluation.",
        f"Compact iterative prepared apply takes {value('circulant', 'compact_iterative_apply'):.3f} us versus {value('circulant', 'packed_iterative_apply'):.3f} us for baseline ({-reduced(value('circulant', 'packed_iterative_apply'), value('circulant', 'compact_iterative_apply')):.2f}% more time). Fewer stored coefficients do not guarantee faster application.",
        f"Expanded sharing preserves the baseline evaluator: prepared iterative apply takes {value('circulant', 'expanded_iterative_apply'):.3f} us, while prepare + apply falls from {value('circulant', 'packed_iterative_cold'):.3f} to {value('circulant', 'expanded_iterative_cold'):.3f} us. Compact prepare + apply is {value('circulant', 'compact_iterative_cold'):.3f} us.",
    ]
    caveats = [
        "Times are medians of batch means, not per-call latency percentiles. P25/P75 in summary.csv and shaded charts describe the nine batch means.",
        f"One fixed random matrix per kind/size, 16 rotating input vectors, {metadata['repeats']} repeats x {metadata['iterations_per_sample']} calls, three warmup calls per phase. Phase order is shuffled within each size/repeat. Kinds run sequentially; there is no CPU affinity, frequency lock or isolated host.",
        "All plans use iterative preparation. Recursive/iterative labels refer only to evaluation. Cold includes plan preparation, one allocation-based application, and destruction; it does not flush CPU caches or represent process startup.",
        "Prepared apply includes output/workspace allocation, result checksum and destruction. Reuse excludes allocations but includes validation/checksum; preparing the plan is measured separately. Caller inputs are generated outside all timed regions.",
        "Memory is requested new/delete payload in a separate profiling executable, not RSS or total program memory. Inputs, allocator metadata, stack/recursion frames and object headers are excluded; plan_object_bytes is reported separately. Brute force never allocates the dense NxN matrix.",
        "G/H sharing reduces coefficient preparation and retained coefficient storage. Vector arithmetic counts stay unchanged. General Toeplitz is a control and uses the original layout without G/H sharing.",
        "These are local measurements of these implementations, compiler and machine. Runtime gains need not grow monotonically with N, and the experiment does not establish global optimality or a new asymptotic runtime class.",
    ]
    sections = []
    markdown = ["# G/H sharing experiment results", "", f"Local run: {metadata['report_date_local']} (Asia/Taipei). N=1..{n}. Raw sources/data/binary hashes: [metadata.json](metadata.json).", "",
                "[Design and reproduction](../README.md) · [Full HTML report](report.html) · [All timing summaries](summary.csv) · [Memory counts](memory.csv)", "",
                "## Findings", "", *[f"- {line}" for line in finding], "", "## N=" + str(n) + " comparison", "",
                "Times below are microseconds/call; live payload is bytes. Brute cold = apply (no plan).", ""]
    for kind, title in zip(KINDS, KIND_LABELS):
        headers = ("Variant", "Prepare us", "Apply us", "Reuse us", "Cold us", "Coefficients B", "Live payload B")
        table = []
        for variant in VARIANTS:
            is_brute = variant == "brute"
            prefix = variant.split("_")[0]
            mem = memory[(kind, n, variant)]
            table.append([variant, "—" if is_brute else f"{value(kind, prefix + '_prepare'):.3f}",
                          f"{value(kind, variant + '_apply'):.3f}",
                          f"{value(kind, variant + '_reuse'):.3f}",
                          f"{value(kind, 'brute_apply' if is_brute else variant + '_cold'):.3f}",
                          f"{mem['coefficient_bytes']:,}", f"{mem['steady_heap_bytes']:,}"])
        markdown += [f"### {title}", "", "| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
        markdown += ["| " + " | ".join(row) + " |" for row in table]
        markdown += [""]
        sections.append(f"<h3>{html.escape(title)}</h3><div class='scroll'><table><thead><tr>" +
                        "".join(f"<th>{html.escape(h)}</th>" for h in headers) + "</tr></thead><tbody>" +
                        "".join("<tr>" + "".join(f"<td>{html.escape(x)}</td>" for x in row) + "</tr>" for row in table) + "</tbody></table></div>")
    markdown += ["## Charts", "", "![Runtime](runtime.png)", "", "![Memory](memory.png)", "", "![Preparation ablation](preparation.png)", "",
                 "## Method and limits", "", *[f"- {line}" for line in caveats], "",
                 "## Validation", "", "```text", metadata["logs"]["test"].strip(), metadata["logs"]["memory"].strip(), "```", "",
                 f"All {sum(len(values) for values in grouped.values()):,} saved timing samples are available in raw-toeplitz.csv, raw-circulant.csv and raw-unit-circulant.csv. Source hashes were checked before/after measurement. Figures/tables are generated by report.py.", ""]
    (folder / "README.md").write_text("\n".join(markdown), encoding="utf-8")
    embedded = []
    for name, title in (("runtime", "Runtime: brute force, recursive and iterative"),
                        ("memory", "Live heap payload"), ("preparation", "Preparation ablation")):
        data = base64.b64encode((folder / f"{name}.png").read_bytes()).decode("ascii")
        embedded.append(f"<section><h2>{title}</h2><img alt='{title}' src='data:image/png;base64,{data}'></section>")
    page = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>G/H Sharing Experiment</title><style>
body{margin:0;background:#f3f6fa;color:#172033;font:16px/1.65 system-ui,sans-serif}main{max-width:1380px;margin:auto;padding:36px 26px}
h1{font-size:38px;line-height:1.2}h2{margin:32px 0 12px}h3{margin:22px 0 8px}.lead{max-width:1000px;font-size:19px}section,.card{background:white;padding:22px 26px;margin:24px 0;border-radius:12px;border:1px solid #dce4ef}
img{display:block;width:100%;height:auto}.scroll{overflow:auto}table{border-collapse:collapse;width:100%;font-size:14px;font-variant-numeric:tabular-nums}th,td{text-align:right;padding:9px 12px;border-bottom:1px solid #e0e6ef;white-space:nowrap}th:first-child,td:first-child{text-align:left}th{background:#eef3fa}li{margin:10px 0}a{color:#1553a6}pre{white-space:pre-wrap;font-size:13px}.muted{color:#526077}
</style><main><p class="muted">DYNAMIC MATRIX MULTIPLICATION · ISOLATED EXPERIMENT</p><h1>Share G/H coefficients once</h1>
<p class="lead">同一個 A 矩陣可以共用預計算與係數儲存；G/H 的輸入向量不同，乘法結果仍須分別計算。實驗分開量測這兩項改善，也保留 brute force、recursive、iterative 比較。</p>
"""
    page += f"<p class='muted'>Local run: {metadata['report_date_local']} · N=1..{n} · GF(2^8), modulus 0x11B · {html.escape(metadata['compiler_driver_this_run'])}</p>"
    page += "<p><a href='../README.md'>Design and reproduction</a> · <a href='summary.csv'>Timing CSV</a> · <a href='memory.csv'>Memory CSV</a> · <a href='metadata.json'>Provenance</a></p>"
    page += "<section><h2>Measured findings</h2><ul>" + "".join(f"<li>{html.escape(s)}</li>" for s in finding) + "</ul></section>"
    page += f"<section><h2>N={n}: all variants</h2><p>Times: microseconds/call. Lower is better. Live payload = retained coefficients + output + workspace.</p>" + "".join(sections) + "</section>"
    page += "".join(embedded)
    page += "<section><h2>Method and limits</h2><ul>" + "".join(f"<li>{html.escape(s)}</li>" for s in caveats) + "</ul></section>"
    page += "<section><h2>Validation</h2><pre>" + html.escape(metadata["logs"]["test"] + metadata["logs"]["memory"]) + "</pre></section></main></html>"
    (folder / "report.html").write_text(page, encoding="utf-8")
    print("\n".join(finding))
    print(f"Generated tables, PNG/SVG charts and self-contained report body in {folder}")


if __name__ == "__main__":
    main()
