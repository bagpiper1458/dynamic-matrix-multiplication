"""Build the Chinese methods/time/space report from overview's verified rows."""
import base64
from html import escape


def build_report(folder, rows, metadata):
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    kinds = ("toeplitz", "circulant", "unit-circulant")
    labels = ("Toeplitz (control)", "Circulant", "Unit-sum circulant")
    variants = ("brute", "packed_recursive", "packed_iterative", "expanded_recursive",
                "expanded_iterative", "compact_recursive", "compact_iterative")
    names = ("Brute force", "Packed recursive", "Packed iterative", "Expanded recursive",
             "Expanded iterative", "Compact recursive", "Compact iterative")
    colors = {"brute": "#64748b", "packed": "#2563eb", "expanded": "#bc6511", "compact": "#168568"}
    selected = {(r["kind"], r["variant"]): r for r in rows if r["N"] == 1024}
    assert len(selected) == 21

    # Split timing and space into independently usable figures.
    fig, axes = plt.subplots(3, 2, figsize=(13, 11.5), sharey=True)
    for col, (stage, heading) in enumerate((("apply", "Prepared application"),
                                           ("cold", "Preparation + one application"))):
        maximum = max(r[f"{stage}_p75_us"] for r in selected.values())
        for line, kind in enumerate(kinds):
            ax = axes[line, col]
            for i, variant in enumerate(variants):
                r = selected[kind, variant]
                value, low, high = (r[f"{stage}_{s}_us"] for s in ("median", "p25", "p75"))
                ax.barh(i, value, height=.62, color=colors[variant.split("_")[0]])
                ax.errorbar(value, i, xerr=[[value-low], [high-value]], fmt="none",
                            ecolor="#17212e", capsize=2, linewidth=.8)
                ax.text(high+maximum*.018, i, f"{value:.1f}", va="center", fontsize=9)
            ax.set_yticks(range(7), names)
            ax.set_xlim(0, maximum*1.22)
            ax.set_xlabel("Time / call (microseconds)")
            ax.set_axisbelow(True)
            ax.grid(axis="x", alpha=.16)
            if line == 0:
                ax.set_title(heading, pad=12)
            if col == 0:
                ax.set_ylabel(labels[line], labelpad=15)
    axes[0, 0].invert_yaxis()
    fig.suptitle("Time comparison | N = 1024 | Lower is better", y=.988, fontsize=17)
    fig.text(.5, .953, f"{metadata['report_date_local']} | Clang 18.1.6 / -O3 | All 7 current variants",
             ha="center", fontsize=10)
    fig.legend(handles=[Patch(facecolor=c, label=n.capitalize()) for n, c in colors.items()],
               loc="upper center", bbox_to_anchor=(.5, .944), ncol=4, frameon=False)
    fig.text(.035, .037, "Median of 9 batch means (64 calls each); whiskers: P25-P75 of those means.", fontsize=9)
    fig.text(.035, .019, "Prepared application includes output/work allocation. All plan preparation is iterative.", fontsize=9)
    fig.tight_layout(rect=(0, .065, 1, .91), h_pad=2.3, w_pad=2)
    for extension in ("png", "svg"):
        fig.savefig(folder / f"final-time-n1024.{extension}", dpi=170)
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(16, 5.5), sharey=True)
    component_colors = ("#2563eb", "#ea9c29", "#168568")
    maximum = max(r["steady_heap_bytes"] for r in selected.values()) / 1024
    for col, kind in enumerate(kinds):
        ax = axes[col]
        for i, variant in enumerate(variants):
            r = selected[kind, variant]
            coefficient = r["coefficient_bytes"]
            workspace = r["steady_heap_bytes"]-coefficient-1024
            assert workspace >= 0
            left = 0
            for amount, color in zip((coefficient, 1024, workspace), component_colors):
                ax.barh(i, amount/1024, left=left, color=color, height=.62)
                left += amount/1024
            ax.text(left+maximum*.018, i, f"{left:.1f}", va="center", fontsize=9)
        ax.set_yticks(range(7), names)
        ax.set_title(labels[col], pad=12)
        ax.set_xlabel("Requested live heap payload (KiB)")
        ax.set_xlim(0, maximum*1.19)
        ax.set_axisbelow(True)
        ax.grid(axis="x", alpha=.16)
    axes[0].invert_yaxis()
    fig.suptitle("Space comparison | N = 1024 | Coefficients + output + workspace", y=.99, fontsize=16)
    fig.legend(handles=[Patch(facecolor=c, label=n) for c, n in
                        zip(component_colors, ("Coefficients", "Output", "Workspace"))],
               loc="upper center", bbox_to_anchor=(.5, .927), ncol=3, frameon=False)
    fig.text(.03, .045, "Excludes inputs, stack, object headers and allocator overhead; not RSS or preparation peak. 1 KiB = 1024 bytes.", fontsize=9)
    fig.text(.03, .012, "Brute force generates matrix entries on demand. Compact shares coefficients; the iterative vector workspace remains full-sized.", fontsize=9)
    fig.tight_layout(rect=(0, .10, 1, .83), w_pad=2)
    for extension in ("png", "svg"):
        fig.savefig(folder / f"final-space-n1024.{extension}", dpi=170)
    plt.close(fig)

    def table(headers, body):
        return '<div class="table-wrap"><table><thead><tr>' + ''.join(
            f'<th>{escape(str(x))}</th>' for x in headers) + '</tr></thead><tbody>' + ''.join(
            '<tr>' + ''.join(f'<td>{escape(str(x))}</td>' for x in row) + '</tr>' for row in body
        ) + '</tbody></table></div>'

    methods = table(("方法", "係數準備與儲存", "向量運算方式", "比較目的"), (
        ("Brute force", "無預計算；按需取得矩陣元素", "逐列累加 N 個乘積", "直接算法基準"),
        ("Packed recursive", "通用分解；完整係數陣列", "依序遞迴求 F、G、H；重用暫存", "遞迴與較小工作空間"),
        ("Packed iterative", "與 Packed recursive 相同", "迴圈展開、逐項乘法、逐層收合", "完整布局下的迭代運算"),
        ("Expanded recursive", "G/H 係數只算一次，再複製至完整排列", "沿用 Packed recursive 求值函式", "分離係數計算共用的效果"),
        ("Expanded iterative", "G/H 係數只算一次，再複製至完整排列", "沿用 Packed iterative 求值函式", "縮短準備、保留原本迭代布局"),
        ("Compact recursive", "G/H 係數只算一次、只存一份", "兩個子問題指向同一份係數；分別運算", "減少係數儲存並維持小暫存"),
        ("Compact iterative", "G/H 係數只算一次、只存一份", "完整向量工作陣列；共享係數分段取用", "測量壓縮儲存與存取成本的取捨"),
    ))
    time_tables = []
    space_tables = []
    for kind, label in zip(kinds, labels):
        time_rows, space_rows = [], []
        for variant, name in zip(variants, names):
            r = selected[kind, variant]
            time_rows.append([name] + ["—" if r[f"{s}_median_us"] == "" else
                                      f"{r[f'{s}_median_us']:.3f}" for s in ("prepare", "apply", "reuse", "cold")])
            coefficient = r["coefficient_bytes"]
            space_rows.append((name, f"{coefficient:,}", "1,024",
                               f"{r['steady_heap_bytes']-coefficient-1024:,}",
                               f"{r['steady_heap_bytes']:,}", f"{r['cold_peak_bytes']:,}"))
        time_tables.append(f'<h3>{label}</h3>' + table(
            ("方法", "準備", "準備後運算", "重用輸出／工作陣列", "準備＋一次運算"), time_rows))
        space_tables.append(f'<h3>{label}</h3>' + table(
            ("方法", "係數 B", "輸出 B", "工作陣列 B", "常駐合計 B", "準備＋運算峰值 B"), space_rows))

    c = {v: selected['circulant', v] for v in variants}
    reduction = lambda after, before: 100*(1-after/before)
    apply_drop = reduction(c['expanded_iterative']['apply_median_us'], c['brute']['apply_median_us'])
    cold_drop = reduction(c['expanded_iterative']['cold_median_us'], c['brute']['cold_median_us'])
    prepare_drop = reduction(c['expanded_iterative']['prepare_median_us'], c['packed_iterative']['prepare_median_us'])
    extra_cold_drop = reduction(c['expanded_iterative']['cold_median_us'], c['packed_iterative']['cold_median_us'])
    recursive_space_drop = reduction(c['compact_recursive']['steady_heap_bytes'], c['packed_recursive']['steady_heap_bytes'])
    iterative_space_drop = reduction(c['compact_iterative']['steady_heap_bytes'], c['packed_iterative']['steady_heap_bytes'])
    compact_slow = -reduction(c['compact_iterative']['apply_median_us'], c['packed_iterative']['apply_median_us'])

    def picture(name, alt):
        data = base64.b64encode((folder / name).read_bytes()).decode('ascii')
        return f'<img alt="{escape(alt)}" src="data:image/png;base64,{data}">'

    document = f'''<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dynamic Multiplication｜方法介紹與時間、空間比較</title>
<style>
:root{{font-family:"Segoe UI","Microsoft JhengHei",sans-serif;color:#162b40;background:#f1f5f9;line-height:1.75}}
body{{margin:0}}main{{max-width:1160px;margin:auto;background:white;padding:44px 54px 70px}}
h1{{font-size:32px;line-height:1.35}}h2{{font-size:25px;margin-top:48px;padding-top:12px;border-top:2px solid #d9e4ef}}
h3{{font-size:19px;margin-top:28px}}p{{margin:14px 0}}.eyebrow{{color:#2563eb;font-weight:700;letter-spacing:.06em}}
.lead{{font-size:20px}}.note{{background:#f1f5f9;padding:16px 20px;border-left:4px solid #2563eb}}
.formula{{background:#ecf4fa;padding:18px 24px;font-family:Consolas,monospace;overflow-x:auto;white-space:pre;line-height:1.8}}
.table-wrap{{overflow-x:auto;margin:18px 0}}table{{border-collapse:collapse;width:100%;font-size:14px}}
th{{background:#eaf0f8;text-align:left}}th,td{{padding:11px 12px;border-bottom:1px solid #dbe3ed;vertical-align:top}}
tbody tr:nth-child(even){{background:#fafcff}}td:first-child{{font-weight:600;min-width:145px}}
img{{display:block;width:100%;height:auto;margin:24px 0}}li{{margin:10px 0}}a{{color:#1d4ed8}}
.small{{font-size:13px;color:#475569}}blockquote{{margin:20px 0;padding:18px 24px;background:#edf7f2;border-left:4px solid #168568}}
@media(max-width:700px){{main{{padding:25px 18px}}h1{{font-size:27px}}}}
@media print{{body{{background:white}}main{{padding:0;max-width:none}}h2,h3{{break-after:avoid}}tr,img{{break-inside:avoid}}}}
</style></head><body><main>
<p class="eyebrow">研究實作與實驗報告 · 2026-11-21 量測資料</p>
<h1>Dynamic Multiplication<br>各種方法的介紹與最終比較成果</h1>
<p class="lead">以三分支分解降低乘法數，再透過係數共用改善準備成本與儲存；分別量出速度與空間的取捨。</p>
<p>範圍為目前七個 C++ 版本、三種矩陣、N = 1, 2, 4, …, 1024，共 231 個方法／類別／尺寸組合。
下方用 N = 1024 呈現代表案例；完整尺寸保留在 CSV。這份報告重新整理既有同批資料，未新增效能量測。</p>

<h2>一、各種方法如何運作</h2>
<p>令矩陣維度 N = 2ⁿ、L = 3ⁿ。所有元素屬於 GF(2⁸)，每個元素為 1 byte；加法是 XOR（⊕），乘法使用多項式 0x11B 約簡。</p>
<p><strong>Brute force：</strong>對每個輸出，直接計算該列與向量的內積，總共 N² 次 GF 乘法。
本實作按需取得 Toeplitz／Circulant 元素，不配置完整 N × N 矩陣。</p>
<p><strong>Dynamic Multiplication：</strong>利用 Toeplitz 分塊後左上與右下相同的結構，把四個區塊乘法改成三個子問題：</p>
<div class="formula">A = [[A₀, A₁], [A₂, A₀]],    B = [B₀; B₁]
F = A₀(B₀ ⊕ B₁)
G = (A₀ ⊕ A₁)B₁
H = (A₀ ⊕ A₂)B₀
AB = [F ⊕ G; F ⊕ H]</div>
<p>持續分解後，向量求值的乘法數從 4ⁿ 降到 3ⁿ，另有 3(3ⁿ − 2ⁿ) 次 XOR，不含係數準備。
row sum 為 1 的 Circulant 可省略 N 次乘以 1，剩下 L − N 次 GF 乘法。操作數較少不保證每個實作都較快。</p>
<p><strong>Recursive：</strong>依序求解 F、G、H，完成子問題後合併，並重用暫存空間；2 × 2 底層直接計算。
<strong>Iterative：</strong>以迴圈把向量片段 (左, 右) 展開成 (左 ⊕ 右, 右, 左)，對最底層逐項乘上預計算係數，
再由小到大收合成 (F ⊕ G, F ⊕ H)。目前迭代版保存完整 L 個位置的向量工作陣列。</p>
<p>係數只依賴矩陣 A，因此固定 A、改變 B 時可以共用已準備的 plan。A 改變時需要重新準備。</p>
{methods}
<div class="note"><strong>兩個比較維度：</strong>Packed／Expanded／Compact 決定係數如何準備與儲存；recursive／iterative 決定如何對輸入向量求值。
本次所有 plan 都使用迭代方式準備，表中的 recursive 指的是向量求值。</div>
<p>對 Circulant，A₁ = A₂，因此 G、H 使用同一個係數矩陣 C = A₀ ⊕ A₁。
可以共用 C 的計算與儲存，但 G = CB₁、H = CB₀ 的輸入不同，仍須分別求值。
一般 Toeplitz 不具有這項相等關係，Expanded／Compact 在該對照組保留原本完整布局。</p>
<p>例如 4 × 4 Circulant，以 a₀、a₁、a₂、a₃ 表示第一欄，s = a₀ ⊕ a₁ ⊕ a₂ ⊕ a₃：</p>
<div class="formula">完整係數：[a₀, a₀⊕a₃, a₀⊕a₁ | a₀⊕a₂, s, s | a₀⊕a₂, s, s]  → 9 bytes
Compact ：[a₀, a₀⊕a₃, a₀⊕a₁, a₀⊕a₂, s]                    → 5 bytes</div>
<p>Expanded 共用計算後仍還原成九個位置；Compact 只保存五個位置，運算時讓多個乘積位置取用同一份係數。</p>

<h2>二、時間比較成果</h2>
<p>分別看四個情境：①準備係數；②係數已準備、配置輸出與工作陣列後運算；③連輸出與工作陣列也重用；
④重新準備加上一次運算。表中單位皆為微秒／次（µs），越低越好。四個情境獨立量測，中位數不必精確相加。</p>
{picture('final-time-n1024.png', '七種方法、三種矩陣的準備後運算與準備加一次運算時間')}
{''.join(time_tables)}
<ul>
<li><strong>Dynamic Multiplication 的時間收益：</strong>N = 1024 Circulant 的 Expanded iterative，準備後運算由 brute force 的 580.923 降到 108.100 µs，減少 {apply_drop:.1f}%；
納入準備後由 580.923 降到 163.791 µs，減少 {cold_drop:.1f}%。這兩個百分比描述不同使用情境。</li>
<li><strong>Expanded 的額外收益：</strong>相對 Packed，Circulant 準備由 103.581 降到 54.619 µs，減少 {prepare_drop:.1f}%；
iterative 的準備加一次運算由 213.258 降到 163.791 µs，減少 {extra_cold_drop:.1f}%。108.412 與 108.100 µs 的準備後差距很小，宜解讀為接近。</li>
<li><strong>Compact 的時間取捨：</strong>Circulant 的 Compact iterative 準備後運算為 131.245 µs，比 Packed iterative 多 {compact_slow:.1f}%。
係數取用方式改變；尚未以額外實驗分離快取、位址計算或編譯器向量化的影響。</li>
<li><strong>Toeplitz 對照：</strong>準備後 iterative 約 108.6 µs、brute force 約 212.0 µs；納入準備後 iterative 約 217–221 µs。
這個案例只做一次乘法時，預計算成本會抵銷運算收益；recursive 約 272 µs，也沒有因乘法數較少而勝過 brute force。</li>
<li><strong>Unit-sum Circulant：</strong>Expanded iterative 的準備加一次運算為 174.248 µs，該案例在七版中最低；
省略乘以 1 的理論優化也不能保證所有實測都快於一般 Circulant。</li>
</ul>

<h2>三、空間比較成果</h2>
<p>將空間拆成<strong>係數、輸出、工作陣列</strong>。圖中為三者常駐合計；表格另列準備加一次運算流程中的最高配置量。
數值是獨立程序追蹤 new/delete 的 requested heap payload，不是整個程序的 RAM／RSS；排除輸入、物件本體、allocator 額外成本及 call stack。</p>
<div class="formula">N = 2ⁿ，L = 3ⁿ，以下為 N ≥ 2 時的 bytes：
Brute force：                 N
Packed / Expanded recursive： L + N + (2N − 4)
Packed / Expanded iterative： L + N + L
Circulant Compact recursive： (L + 1)/2 + N + (2N − 4)
Circulant Compact iterative： (L + 1)/2 + N + L</div>
{picture('final-space-n1024.png', '三種矩陣下各版本的係數、輸出、工作陣列分量')}
{''.join(space_tables)}
<ul>
<li><strong>係數儲存約減半：</strong>N = 1024 Circulant／Unit-sum Circulant 由 59,049 降到 29,525 bytes。
這是 (L + 1)/2 的結構共享；與數值剛好相同的去重不同。</li>
<li><strong>Recursive 的總配置量減少 {recursive_space_drop:.1f}%：</strong>62,117 → 32,593 bytes。
在本次 Dynamic Multiplication 六個變體中，Compact recursive 的常駐合計最小。</li>
<li><strong>Iterative 的總配置量減少 {iterative_space_drop:.1f}%：</strong>119,122 → 89,598 bytes。
工作陣列仍需要 59,049 bytes，因此整體沒有減半。</li>
<li><strong>Expanded 不減少常駐係數：</strong>它仍存完整 L 個係數，空間與相同求值方式的 Packed 一致。</li>
<li><strong>Brute force 額外空間最少：</strong>本實作僅配置 1,024 bytes 輸出，沒有完整矩陣配置。
不能宣稱 Compact 的記憶體比此 brute force 更小。</li>
</ul>
<p>Recursive 的暫存工作空間是 O(N)，但把預計算係數納入後，整體仍是 Θ(3ⁿ)；Compact 也仍為 Θ(3ⁿ)。
本次共享改善的是常數因子，不能宣稱又降低了整體空間或時間的漸近複雜度。</p>

<h2>四、面試時如何說明</h2>
<blockquote>我的方法先利用結構化矩陣分解，把 N² 次乘法降到 N<sup>log₂3</sup> 次，並實作遞迴與迭代兩種求值方式。
接著辨認 Circulant 子問題共用的係數，分成只共用計算的 Expanded，以及計算、儲存都共用的 Compact。
在這次 1024 × 1024 Circulant 測試，Expanded iterative 的準備後運算時間比 brute force 少約 {apply_drop:.0f}%，
連準備一起算則少約 {cold_drop:.0f}%；Compact recursive 則比原本 recursive 的係數、輸出與工作陣列合計少約 {recursive_space_drop:.0f}%。
因此我能依使用情境，選擇較快的求值方式或較小的儲存配置。</blockquote>
<p><strong>選擇依據：</strong>固定矩陣、反覆換向量，重點看 apply／reuse；矩陣常改且只算一次，重點看準備加一次運算；
需要同時保存很多矩陣的 plan，係數儲存量尤其重要。這些結果描述目前實作與測試環境，未證明全域最佳。</p>

<h2>五、驗證、量測與資料範圍</h2>
<p>既有驗證紀錄通過：65,536 組 scalar 乘法獨立 oracle、72 組共用 fixture、Expanded／Compact × recursive／iterative 至 N = 1024、
compact 與完整係數逐項對應、N ≤ 32 的獨立 dense oracle、零值與更換輸入、尺寸／alias／workspace／guard 檢查。
231 組記憶體案例符合配置不變量，全部 reuse 路徑每次呼叫為零 heap allocation。</p>
<p>本機 Windows 11、Clang 18.1.6、-O3；每個矩陣類別與尺寸使用一個固定計時矩陣、16 個輪替向量，
每階段暖機三次，9 組 × 每組 64 次，打亂階段順序。報告九個批次平均值的中位數，誤差棒為這九筆的 P25/P75，
不是逐次呼叫的延遲百分位數。時間與 heap profiling 分開；未鎖頻、綁定 CPU 或隔離背景程序。</p>
<p>cold 指重建 plan 的生命週期，沒有清除 CPU cache。最終總覽只比較同批量測的七個 C++ 版本；
更早的指標樹、hash-layout 與 Python 歷史計時沒有拼入，若要加入需在同樣條件重測。</p>
<p><a href="comparison-all.csv">所有尺寸的 231 組比較 CSV</a> · <a href="metadata.json">量測設定與原始檔案雜湊</a> ·
<a href="report.html">原有跨尺寸圖表報告</a> · <a href="../shared_matrix.hpp">共享係數實作</a> · <a href="../../../cpp/packed_matrix.hpp">Packed 與 brute force 實作</a></p>
<p class="small">這份 HTML 已內嵌圖表，可單獨保存閱讀；CSV 與程式碼連結需保留相對目錄。量測資料由 overview.py 核對原始雜湊後彙整。
產生方式：從專案根目錄執行 python experiments/shared-gh/overview.py。</p>
</main></body></html>'''
    (folder / 'technical-comparison.zh-TW.html').write_text(document, encoding='utf-8')
