"""Compare all seven current variants using the saved, same-run raw samples.

This adds presentation views only; it does not rerun or overwrite measurements.
"""
import argparse
import csv
import hashlib
import json
import os
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
KINDS = ("toeplitz", "circulant", "unit-circulant")
LABELS = ("Toeplitz (control)", "Circulant", "Unit-sum circulant")
VARIANTS = ("brute", "packed_recursive", "packed_iterative", "expanded_recursive",
            "expanded_iterative", "compact_recursive", "compact_iterative")
NAMES = ("Brute force", "Packed / recursive", "Packed / iterative",
         "Expanded / recursive", "Expanded / iterative",
         "Compact / recursive", "Compact / iterative")


def percentile(values, fraction):
    ordered = sorted(values)
    position = (len(ordered)-1)*fraction
    low = int(position)
    high = min(low+1, len(ordered)-1)
    return ordered[low] + (ordered[high]-ordered[low])*(position-low)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=HERE / "results")
    parser.add_argument("--size", type=int, default=1024)
    args = parser.parse_args()
    folder = args.results
    metadata = json.loads((folder / "metadata.json").read_text(encoding="utf-8"))
    for name, expected in metadata["data_sha256"].items():
        actual = hashlib.sha256((folder / name).read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Original measurement hash mismatch: {name}")
    samples = defaultdict(list)
    for kind in KINDS:
        with (folder / f"raw-{kind}.csv").open(newline="", encoding="utf-8-sig") as source:
            for row in csv.DictReader(source):
                samples[kind, int(row["N"]), row["phase"]].append(float(row["ms_per_call"])*1000)
    assert all(len(values) == metadata["repeats"] for values in samples.values())
    with (folder / "memory.csv").open(newline="", encoding="utf-8-sig") as source:
        memory = {(r["kind"], int(r["N"]), r["variant"]): r for r in csv.DictReader(source)}
    sizes = sorted({key[1] for key in samples})
    if args.size not in sizes:
        raise ValueError("Requested size was not measured")
    rows = []
    for kind in KINDS:
        for size in sizes:
            for variant in VARIANTS:
                m = memory[kind, size, variant]
                row = {"kind": kind, "N": size, "variant": variant}
                for stage in ("prepare", "apply", "reuse", "cold"):
                    if stage == "prepare" and variant == "brute":
                        for stat in ("median", "p25", "p75"):
                            row[f"{stage}_{stat}_us"] = ""
                        continue
                    phase = (variant.split("_")[0]+"_prepare" if stage == "prepare" else
                             "brute_apply" if variant == "brute" and stage == "cold" else
                             variant+"_"+stage)
                    values = samples[kind, size, phase]
                    for stat, value in (("median", median(values)), ("p25", percentile(values,.25)),
                                        ("p75", percentile(values,.75))):
                        row[f"{stage}_{stat}_us"] = value
                for field in ("coefficient_bytes", "prepare_peak_bytes", "apply_extra_bytes",
                              "steady_heap_bytes", "cold_peak_bytes", "reuse_allocations", "prepare_xors"):
                    row[field] = int(m[field])
                rows.append(row)
    assert len(rows) == len(KINDS)*len(sizes)*len(VARIANTS)
    assert all(r["reuse_allocations"] == 0 for r in rows)
    with (folder / "comparison-all.csv").open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    selected = {(r["kind"], r["variant"]): r for r in rows if r["N"] == args.size}
    local_plotting = ROOT / ".tools" / "plotting"
    if local_plotting.is_dir():
        sys.path.insert(0,str(local_plotting))
    os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".tools" / "mplconfig"))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch
    plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10,
                         "axes.spines.top": False, "axes.spines.right": False})
    colors = {"brute": "#64748b", "packed": "#2563eb", "expanded": "#bc6511", "compact": "#168568"}
    specs = (("Prepared application", "apply", "Time / call (microseconds)"),
             ("Preparation + one application", "cold", "Time / call (microseconds)"),
             ("Coefficients + evaluation buffers", "memory", "Requested heap payload (KiB)"))
    fig, axes = plt.subplots(3,3,figsize=(17,11.5),sharey=True)
    for col, (heading, stage, xlabel) in enumerate(specs):
        maximum = max((r["steady_heap_bytes"]/1024 if stage == "memory" else r[f"{stage}_p75_us"])
                      for r in selected.values())
        for line, kind in enumerate(KINDS):
            ax = axes[line,col]
            for index, variant in enumerate(VARIANTS):
                row = selected[kind,variant]
                value = row["steady_heap_bytes"]/1024 if stage == "memory" else row[f"{stage}_median_us"]
                ax.barh(index,value,height=.62,color=colors[variant.split("_")[0]],alpha=.9)
                if stage != "memory":
                    low,high = row[f"{stage}_p25_us"],row[f"{stage}_p75_us"]
                    ax.errorbar(value,index,xerr=[[max(0,value-low)],[max(0,high-value)]],
                                fmt="none",ecolor="#17212e",capsize=2,linewidth=.8)
                    label_x = max(value,high)
                else:
                    label_x = value
                ax.text(label_x+maximum*.018,index,f"{value:,.1f}",va="center",fontsize=9)
            ax.set_yticks(range(len(VARIANTS)),NAMES)
            ax.set_xlim(0,maximum*1.22)
            ax.set_xlabel(xlabel)
            ax.set_axisbelow(True)
            ax.grid(axis="x",alpha=.16)
            if line == 0:
                ax.set_title(heading,pad=12,fontsize=12)
            if col == 0:
                ax.set_ylabel(LABELS[line],fontsize=12,labelpad=16)
    axes[0,0].invert_yaxis()
    fig.suptitle(f"All 7 current variants | N = {args.size} | Lower is better",fontsize=17,y=.987)
    fig.text(.5,.952,f"Same-run measurements: {metadata['report_date_local']} (Asia/Taipei) | Clang 18.1.6 / -O3",
             ha="center",fontsize=10)
    fig.legend(handles=[Patch(facecolor=color,label=name.capitalize()) for name,color in colors.items()],
               loc="upper center",bbox_to_anchor=(.5,.944),ncol=4,frameon=False)
    fig.text(.035,.047,"Time: median of 9 batch means (64 calls each); whiskers: P25-P75. Prepared application includes output/work allocation.",fontsize=9)
    fig.text(.035,.028,"Heap: coefficients + output + workspace; excludes inputs, stack, object headers and allocator overhead. 1 KiB = 1024 bytes.",fontsize=9)
    fig.text(.035,.009,"All plans use iterative preparation. Recursive / iterative labels refer to evaluation. Brute force has no preparation phase.",fontsize=9)
    fig.tight_layout(rect=(0,.064,1,.91),h_pad=2.3,w_pad=2)
    for extension in ("png","svg"):
        fig.savefig(folder / f"comparison-n{args.size}.{extension}",dpi=170)
    plt.close(fig)
    if args.size == 1024:
        from final_report import build_report
        build_report(folder, rows, metadata)
        from beginner_report import build_beginner_report
        build_beginner_report(folder, rows, metadata)
    print(f"Verified raw hashes; exported {len(rows)} rows across all sizes and a 21-variant-combination figure at N={args.size}.")
    for kind in KINDS:
        print(kind)
        for variant in VARIANTS:
            r=selected[kind,variant]
            print(f"  {variant}: apply={r['apply_median_us']:.3f} us, cold={r['cold_median_us']:.3f} us, live={r['steady_heap_bytes']} B")


if __name__ == "__main__":
    main()
