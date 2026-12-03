"""Render auditable supplemental results, independently from historical results."""
import argparse
from collections import defaultdict
import csv
import hashlib
import html
import json
from pathlib import Path
import statistics
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
VARIANTS = ('brute','expanded_iterative','compact_iterative','expanded_recursive','compact_recursive')
LABELS = ('Brute force','Expanded iterative','Compact iterative','Expanded recursive','Compact recursive')
COLORS = ('#64748b','#2563eb','#0891b2','#f59e0b','#16a34a')

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def percentile(values, q):
    a = sorted(values); pos = (len(a)-1)*q; low = int(pos)
    return a[low]+(a[min(low+1,len(a)-1)]-a[low])*(pos-low)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--results',type=Path,default=HERE/'results-2026-11-30')
    args = p.parse_args(); dest = args.results
    meta = json.loads((dest/'metadata.json').read_text(encoding='utf-8'))
    for name,digest in meta['data_sha256'].items():
        assert sha(dest/name) == digest, name
    for name,digest in meta['source_sha256'].items():
        if sha(ROOT/name) != digest:
            snapshot = dest/'source-snapshots'/name
            assert snapshot.is_file() and sha(snapshot) == digest, 'Measured source unavailable: '+name
    grouped = defaultdict(list)
    for kind in ('toeplitz','circulant','unit-circulant'):
        for r in csv.DictReader((dest/f'raw-{kind}.csv').open()):
            grouped[kind,int(r['N']),r['variant']].append(float(r['ns_per_call']))
    summary = {k:dict(median_ns=statistics.median(v),p25_ns=percentile(v,.25),p75_ns=percentile(v,.75)) for k,v in grouped.items()}
    for (kind,n,variant),r in summary.items():
        r['speedup_vs_brute'] = summary[kind,n,'brute']['median_ns']/r['median_ns']
    with (dest/'summary.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.writer(f); w.writerow(['kind','N','variant','median_ns','p25_ns','p75_ns','speedup_vs_brute'])
        for k,v in summary.items():w.writerow([*k,*v.values()])
    memory={(r['kind'],int(r['N']),r['variant']):r for r in csv.DictReader((dest/'memory.csv').open())}
    stack={(r['kind'],int(r['N']),r['variant']):r for r in csv.DictReader((dest/'stack-estimates.csv').open())}
    sys.path.insert(0,str(ROOT/'.tools/plotting'))
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    import numpy as np
    plt.rcParams.update({'font.size':10,'axes.spines.top':False,'axes.spines.right':False,'savefig.dpi':170})
    sizes=[2**i for i in range(1,11)]
    for kind in ('circulant','toeplitz','unit-circulant'):
        fig,axes=plt.subplots(1,2,figsize=(13.5,5.6),layout='constrained')
        for variant,label,color in zip(VARIANTS,LABELS,COLORS):
            med=[summary[kind,n,variant]['median_ns']/1000 for n in sizes]
            low=[summary[kind,n,variant]['p25_ns']/1000 for n in sizes]
            high=[summary[kind,n,variant]['p75_ns']/1000 for n in sizes]
            axes[0].plot(sizes,med,'o-',label=label,color=color,markersize=4)
            axes[0].fill_between(sizes,low,high,color=color,alpha=.12)
            axes[1].plot(sizes,[summary[kind,n,variant]['speedup_vs_brute'] for n in sizes],'o-',label=label,color=color,markersize=4)
        axes[0].set(yscale='log',ylabel='Evaluation time (microseconds; log scale)',title='Preallocated evaluation; lower is better')
        axes[1].set(ylabel='Brute-force time / method time',title='Speedup; higher is better')
        for ax in axes:
            ax.set_xscale('log',base=2); ax.set_xticks(sizes,[str(n) for n in sizes],rotation=35)
            ax.set_xlabel('N for an N x N matrix'); ax.grid(alpha=.18)
        axes[0].legend(loc='upper left',fontsize=8)
        fig.suptitle(f'{kind.capitalize()} | reuse only | 11 batch-average samples; median and time IQR\nNo preparation, allocation or checksum in timer; API validation and loop/call overhead included',fontsize=12)
        fig.savefig(dest/f'time-{kind}.png'); fig.savefig(dest/f'time-{kind}.svg'); plt.close(fig)
    fig,axes=plt.subplots(1,2,figsize=(13.5,5.8),layout='constrained')
    y=np.arange(5); left=np.zeros(5)
    for field,label,color in [('coefficient_bytes','Prepared coefficients','#3b82f6'),('output_bytes','Output','#94a3b8'),('workspace_bytes','Workspace','#22c55e')]:
        vals=np.array([int(memory['circulant',1024,v][field]) for v in VARIANTS])/1024
        axes[0].barh(y,vals,left=left,label=label,color=color); left+=vals
    for i,total in enumerate(left):axes[0].text(total+.6,i,f'{total:.2f} KiB',va='center',fontsize=9)
    axes[0].set_yticks(y,LABELS); axes[0].invert_yaxis(); axes[0].set_xlim(0,140)
    axes[0].set(xlabel='Retained heap payload (KiB)',title='Preallocation keeps these buffers resident')
    axes[0].legend(fontsize=8,loc='lower right')
    for v,label,color in zip(VARIANTS,LABELS,COLORS):
        axes[1].plot(sizes,[int(stack['circulant',n,v]['owned_stack_path_bound_bytes']) for n in sizes],'o-',color=color,label=label,markersize=4)
    axes[1].set_xscale('log',base=2);axes[1].set_xticks(sizes,[str(n) for n in sizes],rotation=35)
    axes[1].set(xlabel='N for an N x N matrix',ylabel='Static owned-frame path estimate (bytes)',title='Call stack is separate from the workspace')
    axes[1].grid(alpha=.18); axes[1].legend(fontsize=8)
    fig.suptitle('Circulant | heap at N=1024; stack scaling for this Windows x64 Clang build\nObjects: +96 B per Dynamic method, +24 B for brute output. Stack excludes external memmove and caller.',fontsize=12)
    fig.savefig(dest/'memory-and-stack.png');fig.savefig(dest/'memory-and-stack.svg');plt.close(fig)

    rows=[]
    for v,label in zip(VARIANTS,LABELS):
        t=summary['circulant',1024,v]; m=memory['circulant',1024,v]; s=stack['circulant',1024,v]
        rows.append([label,f"{t['median_ns']/1000:.2f}",f"{t['speedup_vs_brute']:.2f}×",
                     f"{int(m['retained_heap_payload_bytes']):,}",m['total_owner_object_bytes'],
                     f"{int(s['owned_stack_path_bound_bytes']):,}"+('（memmove 另計）' if 'iterative' in v else '')])
    headings=['方法','reuse 時間（µs）','相對 Brute 加速','常駐 heap payload（B）','管理物件（B）','本程式 stack 路徑估計（B）']
    mdtable='| '+' | '.join(headings)+' |\n|'+ '|'.join(['---']*len(headings))+'|\n'+'\n'.join('| '+' | '.join(r)+' |' for r in rows)
    fast=summary['circulant',1024,'expanded_iterative']['median_ns']
    compact_time=summary['circulant',1024,'compact_iterative']['median_ns']
    rec=summary['circulant',1024,'compact_recursive']['median_ns']
    controls=[r['median_ns'] for k,r in summary.items() if k[2]=='empty_control']
    text=f'''# C++ reuse 與記憶體預算補充實驗 · 2026-11-30

沿用現有演算法與 GF(2⁸) kernel，新增「係數、輸出、workspace 先準備」的比較。舊實驗檔案未修改。以下主表為一般 circulant、N=1024；完整資料含三類矩陣與 N=1..1024。

## 主要結果

{mdtable}

- **大尺寸一般 circulant 追求本次最低耗時：Expanded iterative。** N=1024 為 {fast/1000:.2f} µs。
- **時間與空間折衷：Compact iterative。** 相對 Expanded iterative，常駐 heap payload 減少 24.8%，時間增加約 {(compact_time/fast-1)*100:.1f}%。
- **Dynamic 家族內優先省 RAM：Compact recursive。** 32,593 B heap payload，加上本平台約 1,584 B 的求值呼叫路徑估計及 96 B 管理物件；仍快於 Brute 約 {summary['circulant',1024,'compact_recursive']['speedup_vs_brute']:.2f} 倍。
- **最省額外 RAM：Brute force。** 本實作直接索引第一欄，沒有建立 N×N 矩陣。不要說 Dynamic 比它更省記憶體。
- Expanded recursive 與 Compact recursive 本次時間十分接近，不能依微小差距宣稱後者更快。

這些選擇限定於本次尺寸與矩陣類型。小尺寸可能 recursive 或 Brute 較快。一般 Toeplitz 的 compact 沒有 G/H 係數共享優勢；N=1024 的 recursive 在本機也比 Brute 慢，不能把 circulant 結論套用到全部情況。

![一般 circulant 求值時間與加速](time-circulant.png)

![常駐 heap 與 stack 成長](memory-and-stack.png)

## 計時邊界：這次的 reuse 是什麼

計時前完成 matrix/input 產生、plan 準備、output/workspace 配置與初始化、所有輸出的正確性比對、暖機及批次校準。計時期間只重複呼叫現有 `*_into` 求值介面；沒有配置、釋放、checksum、印出資料或操作計數。介面原本的尺寸／alias 檢查仍包含在內。

求值函式位於獨立 translation unit，停用 LTO，避免外層把重複運算消除。每一批的輸出比對與 checksum 在計時結束後執行。每次呼叫仍有真實的函式呼叫、迴圈及輸入選擇成本，因此這是「預配置求值介面耗時」，不是純 GF 算術指令耗時。

另外測 empty control，顯示迴圈、參數傳遞及空函式呼叫的量級。本次各組中位數約 {min(controls):.2f}–{max(controls):.2f} ns；不從正式時間直接扣除，也不能把它當成尺寸檢查或所有管理成本的精確值。極小矩陣尤其應留意這些固定成本。

每類／每尺寸一個固定矩陣、16 個輪替輸入，11 輪打亂方法順序。每批呼叫次數經預先校準（128..262,144，16 的倍數，目標至少 5 ms 或達到上限），校準樣本不納入結果。報告每批平均耗時的中位數與 P25/P75；不是逐次呼叫的 latency percentile。三類共 2,178 筆原始計時樣本，其中 363 筆為 empty control。

主機：{meta.get('cpu_name',meta['processor'])}；{meta['platform']}；Zig 0.13.0 / Clang 18.1.6，C++17、O3、native default、無 LTO。沒有鎖頻、CPU affinity 或 cache flush。沿用正常編譯器最佳化，**沒有關掉 Brute 的向量化**。新測試的呼叫方式、seed 與日期不同，不可直接用新舊時間相減推算 checksum 或配置成本。

## Heap、管理物件與 allocator 分開看

在 N=1024 一般 circulant：

| 組成 | Expanded iterative | Compact iterative | Expanded recursive | Compact recursive |
|---|---:|---:|---:|---:|
| 預備係數 | 59,049 B | 29,525 B | 59,049 B | 29,525 B |
| 輸出 | 1,024 B | 1,024 B | 1,024 B | 1,024 B |
| 工作陣列 | 59,049 B | 59,049 B | 2,044 B | 2,044 B |
| plan + output/workspace 物件 | 96 B | 96 B | 96 B | 96 B |
| 常駐 heap 配置區塊數 | 3 | 3 | 3 | 3 |
| 求值期間新增 heap 配置 | 0 | 0 | 0 | 0 |

本平台 `sizeof(Vector)=24`，`sizeof(SharedPlan)=48`。48 B 已包含係數 vector 的管理欄位，所以 Dynamic 是 48+24+24=96 B，不能再加一次係數 vector 的 24 B。Brute 的輸出 vector 物件為 24 B。這些 owner 物件放在 stack、static storage 或 heap，取決於呼叫者；表中不預先假定位置。

**零 allocation 不等於零記憶體。** reuse 是將配置移到前面，以上緩衝區仍持續存在。表中 heap 是 requested payload，不是 allocator 實際向 OS 取得的大小，更不是 RSS。配置器的 block header、對齊、size-class rounding、保留區／碎片化未量測；不能自行宣稱每塊固定多 8 或 16 B。heap profiler 自己加的追蹤 header 也不是正式程式的配置器成本。

表格沿用歷史口徑，排除原矩陣及輸入向量。若一般 circulant 實際部署同時保留第一欄與一個輸入向量，另加 2N B payload 與兩個 Vector 物件；N=1024 為 2,048+48 B。Dynamic 建好 plan 後可不保留原矩陣，但這是另一種生命週期選擇。測速程式為公平比較同時保留兩個 plan 與 16 個輸入，那不是單一方案的部署 RAM 預算。

`memory.csv` 也保留本次 prepare peak、prepare allocation 數，供區分「準備時峰值」與「求值時常駐」。這次未重測準備時間；舊準備時間比較仍完整保留。

## Recursive stack 如何估算

編譯器以 `-fstack-usage` 產生每個函式的 `.su`，再逐個核對同 flags 生成的組語 prologue。這個 build 的 `.su` 等於保存暫存器與 `sub rsp` 的總和，不含該函式進入時的 8 B return address；我們逐層補上它。callee 的參數 home area 已由 caller frame 計入，不再每層額外加 32 B。

目前 recursive 把 2×2 當成直接計算的葉節點。因此 N=1024 的最深路徑是 `1024→512→256→128→64→32→16→8→4→2`，**10 層**。三個子問題依序執行，同時存活的是一條路徑；不能把全部遞迴節點的 frame 加起來。

| 一般 circulant 的遞迴函式 | 自身 frame | 加上 return address | N=1024 估算 |
|---|---:|---:|---|
| Expanded / packed recursive | 120 B | 128 B | 48+96+10×128 = **1,424 B** |
| Compact recursive | 136 B | 144 B | 48+96+10×144 = **1,584 B** |

48 B 是本測試外部 wrapper，96 B 是 `recursive_into` 的 frame 與 return address。Compact 的 F 分支會進入 packed recursive；分析取所有可能切換深度中最大的一條，本例是持續走 G/H 的 10 層。**單次呼叫的 2,044 B scratch 仍在預配置工作陣列中，不在這 1,584 B stack 裡。**

Iterative 本程式 frame 路徑估計為 Expanded 496 B、Compact 664 B，不隨 N 增加遞迴層數。它們另呼叫外部 `memmove`，所以完整值分別為 `496+M` 與 `max(664,512+M)`，其中 M 包含 memmove 的 return address 與內部 stack，這次未量測。Brute 的一般 circulant 路徑為 352 B；wrapper 尾呼叫先釋放自身 frame，不能把兩個 frame 直接相加。

**這是本機編譯產物的正常有效輸入路徑靜態估計，不是執行期 stack high-water 實測。** 排除呼叫者既有 frame/home area、owner 物件、例外處理、interrupt／RTOS 與未分析的 runtime 函式。韌體預算必須用實際 MCU/SoC、ABI、最佳化設定重新產生 stack report，並加入中斷、任務框架與安全餘量；不能把此 x64 數字直接搬到韌體。

方法依據：[Clang 18 stack usage 選項](https://releases.llvm.org/18.1.1/tools/clang/docs/ClangCommandLineReference.html#cmdoption-clang-fstack-usage)、[Microsoft x64 stack allocation](https://learn.microsoft.com/en-us/cpp/build/stack-usage?view=msvc-170)。

## 驗證與檔案

- 既有完整測試通過：65,536 組 GF scalar oracle、72 組跨語言 fixtures、三類矩陣、係數一致性、changing/zero inputs、alias／尺寸／workspace guard。
- 新計時前比對 2,640 組輸出；所有正式批次的末次輸出亦正確。
- 獨立 heap 程式驗證 165 組情境、2,640 次 reuse 呼叫：全部零配置、零新增 heap payload。
- `.su` 與組語 prologue 全部吻合，遞迴呼叫與 tail-call 路徑檢查通過。

完整三類時間圖：[Toeplitz](time-toeplitz.png)、[unit-sum circulant](time-unit-circulant.png)。原始資料：[一般 circulant](raw-circulant.csv)、[Toeplitz](raw-toeplitz.csv)、[unit-sum circulant](raw-unit-circulant.csv)。

彙整：[summary.csv](summary.csv)；heap／管理資訊：[memory.csv](memory.csv)；stack：[stack-estimates.csv](stack-estimates.csv)、[逐函式 frame](stack-frames.json)、[組語節錄](stack-assembly-excerpts.txt)、[原始 .su](kernels.su)；重現環境與雜湊：[metadata.json](metadata.json)。

面試可說：「我把準備與求值分開，讓係數、輸出和工作區重用，並驗證求值完全不配置 heap。接著把 RAM 拆成係數、工作區、物件管理資訊與呼叫 stack。一般 circulant 的大尺寸測試中，Expanded iterative 最快；Compact iterative 用一部分速度換取較低常駐空間；Compact recursive 更省工作區，但要另外預算遞迴 stack。」
'''
    (dest/'REPORT.md').write_text(text,encoding='utf-8')
    # Standalone, locally viewable report; no external scripts or libraries.
    table='<table><thead><tr>'+''.join('<th>'+html.escape(x)+'</th>' for x in headings)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+html.escape(x)+'</td>' for x in r)+'</tr>' for r in rows)+'</tbody></table>'
    page='''<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>C++ reuse 與記憶體預算</title><style>body{max-width:1150px;margin:40px auto;padding:0 22px;background:#f7f9fc;color:#182638;font:17px/1.75 system-ui,"Microsoft JhengHei",sans-serif}h1{line-height:1.3}h2{margin-top:45px}img{width:100%;background:white;border-radius:12px}table{border-collapse:collapse;width:100%;background:white;font-size:15px}th,td{padding:12px;border-bottom:1px solid #dbe2ea;text-align:left}th{background:#e8eef7}.box{background:#e9f2ff;padding:18px 24px;border-left:5px solid #2563eb}.note{color:#4b5c70}a{color:#205bb8}pre{white-space:pre-wrap;font:15px/1.7 system-ui}</style><h1>C++ reuse 與記憶體預算</h1><p>2026-11-30 · 保留舊實驗，補上預配置求值與 stack／管理資訊。</p>'''
    page+='<div class="box"><b>同一矩陣反覆求值：</b>先準備係數、output 與 workspace，再開始計時。checksum 放在計時外；五種方法全部驗證零新增 heap allocation。</div><h2>一般 circulant，1024×1024</h2>'+table
    page+='<p class="note">時間為 11 個批次平均值的中位數。管理物件與 stack 不含在 heap 欄；stack 為本機正常路徑靜態估計，非韌體實測或程序總記憶體。</p>'
    page+='<h2>時間：先看實測，再談理論</h2><img src="time-circulant.png" alt="五種 reuse 時間及相對 Brute 加速"><h2>空間：工作陣列與呼叫堆疊分開計算</h2><img src="memory-and-stack.png" alt="常駐 heap 與 stack 尺寸成長">'
    page+='<h2>完整方法、限制與結果</h2><p><a href="REPORT.md">完整 Markdown 報告</a> · <a href="summary.csv">時間 CSV</a> · <a href="memory.csv">記憶體 CSV</a> · <a href="stack-estimates.csv">Stack CSV</a> · <a href="metadata.json">重現資訊</a></p><details><summary>展開完整報告文字</summary><pre>'+html.escape(text)+'</pre></details>'
    page+='<h2>控制組：一般 Toeplitz</h2><img src="time-toeplitz.png" alt="Toeplitz 時間與加速"><h2>特殊條件：unit-sum circulant</h2><img src="time-unit-circulant.png" alt="unit-sum circulant 時間與加速"></html>'
    (dest/'index.html').write_text(page,encoding='utf-8')
    derived={'source_sha256':{f.name:sha(f) for f in (HERE/'report.py',HERE/'stack_report.py')},
             'derived_sha256':{f.name:sha(f) for f in dest.iterdir() if f.is_file() and f.name not in meta['data_sha256'] and f.name not in ('metadata.json','report-metadata.json')}}
    (dest/'report-metadata.json').write_text(json.dumps(derived,indent=2)+'\n',encoding='utf-8')
    print(mdtable)
    print('Generated verified CSV summaries, PNG/SVG figures, REPORT.md and index.html')

if __name__ == '__main__':
    main()
