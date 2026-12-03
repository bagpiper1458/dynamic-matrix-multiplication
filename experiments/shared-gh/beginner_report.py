"""A first-time reader's introduction, generated from the verified experiment rows."""
import base64
from html import escape
from pathlib import Path


def build_beginner_report(folder, rows, metadata):
    import matplotlib.pyplot as plt
    from matplotlib import font_manager

    selected = {r['variant']: r for r in rows if r['kind'] == 'circulant' and r['N'] == 1024}
    brute = selected['brute']
    speed = selected['expanded_iterative']
    original = selected['packed_recursive']
    small = selected['compact_recursive']
    speed_gain = 100 * (1-speed['cold_median_us']/brute['cold_median_us'])
    warm_gain = 100 * (1-speed['apply_median_us']/brute['apply_median_us'])
    space_gain = 100 * (1-small['steady_heap_bytes']/original['steady_heap_bytes'])

    font_path = Path('C:/Windows/Fonts/msjh.ttc')
    if font_path.exists():
        font_manager.fontManager.addfont(str(font_path))
        family = font_manager.FontProperties(fname=str(font_path)).get_name()
    else:
        family = ['Noto Sans CJK TC', 'Microsoft JhengHei', 'sans-serif']

    def chart(stem, labels, values, units, colors):
        with plt.rc_context({'font.family': family, 'font.size': 11, 'axes.unicode_minus': False}):
            fig, ax = plt.subplots(figsize=(7.2, 3.2))
            for y, label, value, color in zip((1, 0), labels, values, colors):
                ax.barh(y, value, height=.42, color=color)
                ax.text(value+max(values)*.025, y, f'{value:,.1f}', va='center', fontsize=14, weight='bold')
            ax.set_yticks((1, 0), labels)
            ax.tick_params(axis='y', length=0, pad=12)
            ax.set_xlim(0, max(values)*1.24)
            ax.set_ylim(-.65, 1.65)
            ax.set_xlabel(units, labelpad=12)
            ax.set_axisbelow(True)
            ax.grid(axis='x', color='#e9eef4')
            for side in ('top', 'right', 'left'):
                ax.spines[side].set_visible(False)
            ax.spines['bottom'].set_color('#cbd5e1')
            fig.subplots_adjust(left=.30, right=.97, bottom=.22, top=.96)
            for extension in ('png', 'svg'):
                fig.savefig(folder/f'{stem}.{extension}', dpi=180, facecolor='white')
            plt.close(fig)

    chart('intro-time-n1024', ('直接計算\nBrute force', '速度版本\nExpanded iterative'),
          (brute['cold_median_us'], speed['cold_median_us']), '時間（微秒 µs）｜越短越快', ('#94a3b8', '#2563eb'))
    chart('intro-space-n1024', ('原本遞迴版\nPacked recursive', '省空間版本\nCompact recursive'),
          (original['steady_heap_bytes']/1024, small['steady_heap_bytes']/1024),
          '資料與工作空間（KiB）｜越短越省空間', ('#94a3b8', '#138566'))

    def image(stem, alt):
        data = base64.b64encode((folder/f'{stem}.png').read_bytes()).decode('ascii')
        return f'<img src="data:image/png;base64,{data}" alt="{escape(alt)}">'

    variants = ('brute', 'packed_recursive', 'packed_iterative', 'expanded_recursive',
                'expanded_iterative', 'compact_recursive', 'compact_iterative')
    descriptions = (
        '照每一格直接計算。',
        '保存完整準備資料，逐一解決小問題。',
        '保存完整準備資料，按階段用迴圈處理。',
        '相同的準備工作只做一次，再複製成完整排列；逐一解決小問題。',
        '相同的準備工作只做一次，再複製成完整排列；按階段用迴圈處理。',
        '相同的準備資料只算一次、只存一份；逐一解決小問題。',
        '相同的準備資料只算一次、只存一份；按階段用迴圈處理。',
    )
    variant_rows = ''.join(f'<tr><th>{escape(v.replace("_", " "))}</th><td>{escape(d)}</td></tr>'
                           for v, d in zip(variants, descriptions))
    document = f'''<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Dynamic Multiplication｜先懂方法，再看成果</title>
<style>
:root{{--ink:#173047;--muted:#536579;--blue:#2563eb;--green:#138566;--line:#dce5ee}}
*{{box-sizing:border-box}}body{{margin:0;background:#f2f5f9;color:var(--ink);font-family:"Segoe UI","Microsoft JhengHei",sans-serif;line-height:1.8}}
main{{max-width:1000px;margin:0 auto;background:white;padding:52px 62px 64px}}p{{margin:14px 0}}a{{color:var(--blue);text-underline-offset:3px}}
.kicker{{font-size:14px;letter-spacing:.12em;font-weight:700;color:var(--blue)}}h1{{font-size:40px;line-height:1.35;margin:13px 0 22px}}
.lead{{font-size:21px;max-width:780px}}.lede-note{{color:var(--muted);font-size:15px}}h2{{font-size:28px;line-height:1.5;margin:0 0 18px}}
h3{{font-size:20px;line-height:1.6;margin:0 0 10px}}section{{margin-top:54px;padding-top:28px;border-top:1px solid var(--line)}}
.step{{display:block;color:var(--blue);font-size:13px;letter-spacing:.1em;margin-bottom:7px;font-weight:700}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:16px;margin:22px 0}}.two{{grid-template-columns:repeat(2,1fr)}}
.card{{background:#f4f7fb;border-radius:14px;padding:22px}}.card p{{margin:10px 0 0}}.name{{display:block;font-size:13px;color:var(--muted);font-weight:400}}
.example{{padding:24px;border:1px solid var(--line);border-radius:16px;margin:22px 0}}
.equation{{display:flex;align-items:center;justify-content:center;gap:22px;flex-wrap:wrap;margin:22px 0}}
.matrix{{display:grid;grid-template-columns:repeat(2,66px);gap:7px;border-left:2px solid #8ba0b5;border-right:2px solid #8ba0b5;padding:6px 12px}}
.cell{{height:52px;border-radius:7px;text-align:center;padding-top:7px;font-family:Georgia,serif;font-size:23px;background:#dbeafe;color:#174c99}}
.cell.second{{background:#d9f0e6;color:#166046}}.vector{{display:grid;gap:7px;border-left:2px solid #8ba0b5;border-right:2px solid #8ba0b5;padding:6px 12px}}
.vector .cell{{width:58px;background:#eef2f6;color:#334155}}.operator{{font-size:25px;color:var(--muted)}}.caption{{text-align:center;color:var(--muted);font-size:14px}}
.count-strip{{display:flex;align-items:center;justify-content:space-around;gap:18px;padding:19px;background:#f1f6fd;border-radius:12px;text-align:center}}
.count-strip strong{{display:block;font-size:29px;color:var(--blue)}}.count-strip span{{font-size:14px}}
.note{{border-left:4px solid #b5c7db;padding:3px 0 3px 16px;color:var(--muted)}}.result{{border:1px solid var(--line);border-radius:18px;padding:26px;margin:22px 0}}
.badge{{font-size:13px;font-weight:700;color:var(--blue);letter-spacing:.04em}}.green .badge,.green .metric{{color:var(--green)}}
.metric{{font-size:38px;font-weight:750;line-height:1.3;color:var(--blue);margin:12px 0}}.metric span{{font-size:19px;font-weight:500;color:var(--ink)}}
img{{display:block;width:100%;height:auto;margin:6px 0 12px}}.result p{{margin:12px 0}}.small{{font-size:14px;color:var(--muted)}}
details{{border:1px solid var(--line);border-radius:12px;padding:15px 19px;margin:16px 0}}summary{{cursor:pointer;font-weight:700}}details[open] summary{{margin-bottom:14px}}
.table-wrap{{overflow-x:auto}}table{{border-collapse:collapse;width:100%;font-size:14px}}th,td{{padding:11px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}}
th{{min-width:150px}}.formula{{white-space:pre-wrap;overflow-wrap:anywhere;font-family:Consolas,monospace;background:#f4f7fb;padding:16px;border-radius:8px}}
blockquote{{margin:20px 0;padding:24px 28px;background:#eef6fc;border-radius:14px;font-size:18px}}footer{{margin-top:38px;padding-top:22px;border-top:1px solid var(--line);font-size:14px;color:var(--muted)}}
@media(max-width:700px){{main{{padding:30px 19px}}h1{{font-size:31px}}h2{{font-size:24px}}.grid,.two{{grid-template-columns:1fr}}.result{{padding:17px}}.metric{{font-size:33px}}.equation{{gap:12px}}.matrix{{grid-template-columns:repeat(2,44px);padding:6px 8px}}.cell{{height:43px;padding-top:3px}}.vector .cell{{width:40px}}}}
@media print{{body{{background:white}}main{{max-width:none;padding:0}}h2,h3{{break-after:avoid}}.card,.example,.result,img{{break-inside:avoid}}}}
</style></head><body><main>
<p class="kicker">DYNAMIC MULTIPLICATION · 方法與成果入門</p>
<h1>利用數字排列的規律，<br>讓同一個計算更有效率。</h1>
<p class="lead">我的研究在做一件事：<strong>找出計算中可以省下、重用的工作，讓電腦用不同的步驟，得到相同結果。</strong></p>
<p class="lede-note">先看方法的想法，再看時間與空間兩項成果。公式與七個版本的完整比較，可在下方進階說明中查看。</p>

<section aria-labelledby="problem"><span class="step">01 · 要解決什麼問題</span>
<h2 id="problem">把一組輸入，依照固定規則組合成輸出。</h2>
<p>「矩陣」可以先想成一張數字表，記錄每個輸入要如何組合。電腦經常需要依照這張表，把一組輸入轉成另一組輸出。</p>
<p>我研究的數字表有規律：有些數字會沿斜線或循環方式重複。這個規律提供了減少計算的機會。</p>
<div class="example">
<h3>先看只有兩個輸入的小例子</h3>
<p>下方兩列使用相同的 a₀、a₁，只是位置交換。b₀、b₁ 是要處理的輸入。</p>
<div class="equation" aria-label="二乘二循環矩陣 a0 a1，a1 a0，乘以向量 b0 b1，得到兩個輸出">
<div class="matrix"><div class="cell">a₀</div><div class="cell second">a₁</div><div class="cell second">a₁</div><div class="cell">a₀</div></div>
<span class="operator">×</span><div class="vector"><div class="cell">b₀</div><div class="cell">b₁</div></div>
<span class="operator">→</span><div class="vector"><div class="cell">d₀</div><div class="cell">d₁</div></div></div>
<p>直接計算時，每個輸出需要兩次乘法；兩個輸出一共需要四次。我的方法重新組合中間計算，只做三次乘法，再把結果組合回來。</p>
<div class="count-strip"><div><strong>4 次</strong><span>直接計算的乘法</span></div><span class="operator">→</span><div><strong>3 次</strong><span>重新組合後的乘法</span></div><div><strong>相同</strong><span>最終輸出</span></div></div>
<p class="small">運算採用特定的 8 位元數學規則 GF(2⁸)，其中「相加」是 XOR。此處先看步驟與次數，無須先學會這套數學。</p>
</div>
<p><strong>大矩陣也能用相同想法：</strong>把大問題拆成小問題，反覆運用「四個乘法改成三個」的組合方式。
例如 4 × 4 的情況，乘法數由 16 次變成 9 次。還需要額外的組合工作，所以實際加速多少，必須用程式測量。</p>
</section>

<section aria-labelledby="method"><span class="step">02 · 方法如何改進</span>
<h2 id="method">少算一次，再找出可以重用的工作。</h2>
<div class="grid">
<div class="card"><h3>少做乘法</h3><p>利用數字表的規律，把計算重新組合。這是 Dynamic Multiplication 的核心。</p></div>
<div class="card"><h3>先準備好</h3><p>有些中間資料只取決於那張表，可以先算好。之後輸入換了，只要表沒變，就能繼續使用。</p></div>
<div class="card"><h3>相同資料共用</h3><p>有些小問題需要相同的準備資料，可以只算一次，甚至只存一份，讓它們共同使用。</p></div>
</div>
<p>可以把準備資料想成一張「計算小抄」。相同規則反覆處理新輸入時，就不用每次重新整理小抄。
進一步發現小抄有重複內容，便能選擇共用計算，或連儲存位置也一起共用。</p>
<div class="grid two">
<div class="card"><h3>共用計算，保留完整排列<span class="name">Expanded</span></h3><p>相同的準備資料只算一次，再放回原本排列。這樣可以沿用原本的運算流程，減少準備時間。</p></div>
<div class="card"><h3>計算與儲存都共用<span class="name">Compact</span></h3><p>相同的準備資料只算一次、只存一份。省下儲存空間，但運算時需要依照共用位置取得資料。</p></div>
</div>
<p class="note">共用的是準備資料。兩個小問題若收到不同輸入，仍要各自計算輸出。這項共享適用於 Circulant 的特定結構，一般 Toeplitz 沒有相同收益。</p>
<h3>同一個方法，也有兩種程式安排方式</h3>
<div class="grid two">
<div class="card"><h3>逐一處理小問題<span class="name">Recursive · 遞迴</span></h3><p>把問題拆小，逐一完成後組合答案。這份實作會重用暫存區，因此工作陣列較小。</p></div>
<div class="card"><h3>按階段處理<span class="name">Iterative · 迭代</span></h3><p>用迴圈依序完成展開、乘法、組合。這份實作保留較大的工作陣列，在後面的代表案例中運算較快。</p></div>
</div>
<details><summary>想對照程式名稱：七個版本分別是什麼？</summary>
<p>Packed 是原本保存完整準備資料的版本。Packed／Expanded／Compact 各搭配遞迴、迭代，再加上直接計算，一共七版。
本次所有版本的準備階段都用迴圈；recursive／iterative 名稱指處理輸入向量的階段。</p>
<div class="table-wrap"><table><thead><tr><th>程式名稱</th><th>白話說明</th></tr></thead><tbody>{variant_rows}</tbody></table></div></details>
<details><summary>想看「四次變三次」的計算式</summary>
<p>⊕ 表示 XOR。對前面的 2 × 2 例子，先算三個乘積，再組合兩個輸出：</p>
<div class="formula">F = a₀ × (b₀ ⊕ b₁)
G = (a₀ ⊕ a₁) × b₁
H = (a₀ ⊕ a₁) × b₀

d₀ = F ⊕ G
d₁ = F ⊕ H</div>
<p>G、H 需要同一份 a₀ ⊕ a₁，可以先準備並共用；但它們分別乘上 b₁、b₀，所以兩個乘積仍要各自算。</p></details>
</section>

<section aria-labelledby="time"><span class="step">03 · 時間成果</span>
<h2 id="time">同一份工作，可以更快完成。</h2>
<p>以下選用同一批實驗中的 <strong>1024 × 1024 Circulant</strong> 作為代表案例。
先看「從準備到完成一次運算」總共要花多久。</p>
<div class="result"><div class="badge">速度版本：EXPANDED ITERATIVE</div>
<p class="metric">時間少約 {speed_gain:.0f}% <span>相較直接計算</span></p>
{image('intro-time-n1024', '包含準備的一次運算：直接計算 580.9 微秒，Expanded iterative 163.8 微秒，時間減少約 72%。')}
<p>如果直接計算需要等 100 單位時間，這個版本約等 28 單位就完成。<strong>圖中已包含準備成本。</strong></p>
<p class="small">比較：Brute force → Expanded iterative。微秒是百萬分之一秒，長條越短代表越快。這是本次實測案例，其他尺寸的結果可能不同。</p></div>
<p><strong>如果同一張表要重複使用：</strong>準備資料可以沿用。準備好後，這個版本的單次運算約 108.1 微秒，相對直接計算約少 {warm_gain:.0f}% 時間。</p>
<details><summary>準備資料本身，有變快嗎？</summary>
<p>有。Circulant 原本的準備時間約 103.6 微秒，Expanded 約 54.6 微秒，減少約 47%。
準備好後，Expanded 與原本 Packed iterative 的運算時間接近；這項改動主要改善準備工作。</p>
<p>Compact iterative 省下儲存後，準備後運算反而約多花 21% 時間。因此不能只靠資料變少，就推論程式一定更快。</p></details>
</section>

<section aria-labelledby="space"><span class="step">04 · 空間成果</span>
<h2 id="space">重複的準備資料，可以只存一份。</h2>
<p>空間成果改看<strong>省空間的遞迴版本</strong>，和我原本的遞迴版比較。
這裡計算的是「準備資料＋輸出＋計算暫存區」所需空間。</p>
<div class="result green"><div class="badge">省空間版本：COMPACT RECURSIVE</div>
<p class="metric">空間少約 {space_gain:.0f}% <span>相較原本遞迴版</span></p>
{image('intro-space-n1024', '資料與工作空間：原本 Packed recursive 60.7 KiB，Compact recursive 31.8 KiB，減少約 48%。')}
<p>把原本需要的空間看成 100 格，現在約需要 52 格。主要是把重複的準備資料合併，讓不同小問題共同使用。</p>
<p class="small">比較：Packed recursive → Compact recursive。62,117 → 32,593 bytes；1 KiB = 1,024 bytes。
這是資料與工作陣列的配置量，不包含輸入、呼叫堆疊或整個程式的記憶體。</p></div>
<p><strong>兩張圖展示不同的版本與比較基準：</strong>上一張用速度版本對照直接計算；這一張用省空間版本對照原本遞迴版。
不能把兩項百分比合併成「同一版本比直接計算又快 72%、又省 48% 空間」。</p>
<p>目前直接計算只需要 1 KiB 的額外輸出空間，仍比這些預先準備資料的版本少。
這項成果是在讓 Dynamic Multiplication 本身更省空間。</p>
<details><summary>為什麼準備資料減半，整體空間不一定減半？</summary>
<p>兩種 Compact 版本的準備資料都從 59,049 降到 29,525 bytes，約少一半。
但還要加上輸出與暫存區：遞迴版的暫存較小，合計減少約 47.5%；迭代版保留較大的工作陣列，合計減少約 24.8%。</p></details>
</section>

<section aria-labelledby="takeaway"><span class="step">05 · 如何理解成果</span>
<h2 id="takeaway">用實測結果，選擇適合的版本。</h2>
<div class="grid two">
<div class="card"><h3>希望處理得快</h3><p>本次大型 Circulant 案例中，Expanded iterative 同時減少準備成本，並保留較快的運算流程。</p></div>
<div class="card"><h3>希望準備資料少佔空間</h3><p>Compact 共用儲存；搭配遞迴後，這個案例的資料與工作空間在六個 Dynamic Multiplication 變體中最小。</p></div>
</div>
<p>矩陣大小、類型，以及同一矩陣要使用幾次，都會影響選擇。例如一般 Toeplitz 在這次 1024 × 1024 測試中，
若只做一次並計入準備，直接計算還略快於迭代版本。</p>
<h3>怎麼確認加速沒有算錯？</h3>
<p>先把各版本的輸出與直接計算逐項比對，再量時間。底層的 8 位元乘法也用另一套獨立寫法，檢查全部 65,536 種輸入組合。
時間與空間分開量測，避免量測工具互相干擾。</p>
<details><summary>查看完整實驗、限制與資料</summary>
<p>比較涵蓋 7 個 C++ 版本、3 種矩陣、11 個尺寸，共 231 組。此頁挑選 N = 1024 Circulant 說明；
其他尺寸與類型見完整報告，不能假設每個案例都有相同比例。</p>
<p>測量日期 {escape(metadata['report_date_local'])}，Windows 11、Clang 18.1.6、-O3。每個尺寸與類型使用一個固定計時矩陣、16 個輪替輸入，
9 批 × 每批 64 次，呈現批次平均值的中位數。未鎖定 CPU 頻率或隔離背景程序。</p>
<p>準備好後的計時仍包含輸出與工作陣列配置；含準備計時包含整個 plan 的建立與釋放。
這份介紹沿用既有量測，不混入歷史不同條件的計時。空間統計不包含輸入、物件本體、配置器額外成本、stack 或程序 RSS。</p>
<p><a href="technical-comparison.zh-TW.html">完整技術報告：全部方法與時間、空間表格</a> ·
<a href="comparison-all.csv">231 組比較 CSV</a> · <a href="metadata.json">量測設定與原始資料雜湊</a></p></details>
</section>

<section aria-labelledby="talk"><span class="step">面試講解示例 · 約一分鐘</span>
<h2 id="talk">用這段話帶聽眾走過方法與成果。</h2>
<blockquote>我的研究是讓一類有規律的矩陣運算更有效率。可以把矩陣想成一張固定的數字表，用來把輸入組合成輸出。
我利用它的排列規律，把原本需要四次乘法的小問題，改成三次，並把這個想法用到更大的問題。<br><br>
接著，我發現有些準備資料能重用，便做了兩種改進：一種是相同資料只算一次，另一種連儲存也只留一份。<br><br>
在這次 1024 × 1024 循環矩陣測試，速度版本連準備一起算，比直接計算少約 {speed_gain:.0f}% 時間；
另一個省空間版本，則讓我原本遞迴版的資料與工作空間少約 {space_gain:.0f}%。
這讓我能依照需要處理多快、能用多少空間，選擇適合的實作。</blockquote>
</section>
<footer>本頁圖表已內嵌，可單獨保存閱讀。<a href="technical-comparison.zh-TW.html">進階技術報告</a> 保留原有公式、完整比較與量測細節。
本頁由同一批核對過的原始資料產生。</footer>
</main></body></html>'''
    (folder/'final-comparison.zh-TW.html').write_text(document, encoding='utf-8')
