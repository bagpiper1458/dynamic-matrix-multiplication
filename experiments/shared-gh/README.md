# G/H 係數共享實驗

2026-11-30 補充：[預配置 reuse、stack 與管理成本比較](../reuse-budget/results-2026-11-30/REPORT.md)。此補充保留下列歷史數據，將 checksum 移到計時外，並額外分析本機的遞迴呼叫 stack。

2026-12-03 跨平台修正：記憶體 profiler 分開記錄 vector 可用容量與 `operator new` 配置請求大小，處理 MSVC 大型陣列的額外對齊空間。新增 `*_requested_bytes` 與 `vector_allocator_extra_bytes` 欄；prepare/cold peak 是配置請求峰值，係數、輸出、workspace 與 steady payload 是可用容量。原始 Zig/Clang 資料沒有改寫；當時的已修改程式版本保存在 `results/source-snapshots`，仍依原始雜湊驗證。

這個獨立實驗把「circulant 分解後，G 與 H 使用相同的 A 矩陣」落實成兩種設計，並與既有 brute force、recursive、iterative 實作比較。

**目前結果：預計算與係數儲存確實減少；壓縮係數不保證讓每次向量運算更快。** 因此保留一個偏向速度的 expanded 版本，以及一個偏向係數儲存的 compact 版本。一般 Toeplitz 作為對照。

- [完整結果與圖表](results/README.md)
- [可單獨開啟的 HTML 報告](results/report.html)（圖已內嵌；CSV 連結需保留資料夾）
- [實作](shared_matrix.hpp)、[正確性測試](test.cpp)、[計時程式](compare.cpp)、[記憶體量測](memory.cpp)
- [原始計時資料與執行資訊](results/metadata.json)

原本 `cpp/packed_matrix.hpp` 與歷史實驗結果維持原樣；新實驗從原始 header 引用相同的 GF kernel、brute force 與 packed baseline。這是本機 C++ 實驗，Python 負責執行量測與產生報告，未宣稱已把所有專案版本改成此設計。

## 1. 共用的是 A 的計算與儲存

以下全部在 GF(2^8) 上計算，使用不可約多項式 `0x11B`，加法是 XOR。令矩陣維度為 $N=2^n$；`a_0,a_1,...` 是 **第一欄**，`b_0,b_1,...` 是輸入向量。這和舊推導程式把變數叫做 `row`、實際填入第一欄的方向一致。

對 Toeplitz 的等分區塊：

$$
A=\begin{bmatrix}A_0&A_1\\A_2&A_0\end{bmatrix},\qquad
B=\begin{bmatrix}B_0\\B_1\end{bmatrix},
$$

原本的三個子問題為

$$
F=A_0(B_0\oplus B_1),\qquad
G=(A_0\oplus A_1)B_1,\qquad
H=(A_0\oplus A_2)B_0.
$$

輸出是 $[F\oplus G;\ F\oplus H]$。

當 A 是 circulant 時，$A_1=A_2$，所以令 $C=A_0\oplus A_1$，就得到 $G=CB_1$、$H=CB_0$。C 仍然是 circulant，它的第一欄為

$$c_i=a_i\oplus a_{i+N/2},\qquad 0\le i<N/2.$$

**C 以及由 C 推導出的係數可以只準備一次、只存一份。** 但 $B_0$、$B_1$ 通常不同，因此 G、H 的乘法結果必須分別算。這項改善沒有把全部向量運算的三分支變成兩分支。

這是使用共同子問題結果的 dynamic-programming 思想：係數依賴關係可以共享。F 的矩陣 $A_0$ 一般只是 Toeplitz，因此不把 G/H 相同的假設套用到每一個 Toeplitz 節點，也不透過雜湊搜尋偶然相等的數值。

## 2. 從 4×4 看實作

$$
A=\begin{bmatrix}
a_0&a_3&a_2&a_1\\
a_1&a_0&a_3&a_2\\
a_2&a_1&a_0&a_3\\
a_3&a_2&a_1&a_0
\end{bmatrix},\qquad
B=\begin{bmatrix}b_0\\b_1\\b_2\\b_3\end{bmatrix}.
$$

令 $s=a_0\oplus a_1\oplus a_2\oplus a_3$。原本保存九個係數：

```text
F: [a0,       a0 XOR a3, a0 XOR a1]
G: [a0 XOR a2, s,         s        ]
H: [a0 XOR a2, s,         s        ]
```

新版本只需要五個位置：

```text
compact = [a0, a0 XOR a3, a0 XOR a1, a0 XOR a2, s]
           c0  c1         c2         c3         c4

full leaf order = [c0,c1,c2 | c3,c4,c4 | c3,c4,c4]
```

實際預計算依序需要五次 XOR：`a0 XOR a3`、`a0 XOR a1`、`a0 XOR a2`、`a1 XOR a3`，最後用後兩者算 s。舊的通用 Toeplitz 展開在這個尺寸做 12 次係數 XOR。

代入 `[02,01,01,03]`，完整係數是 `[02,01,03 | 03,01,01 | 03,01,01]`，compact 是 `[02,01,03,03,01]`。其中兩個 `03` 只是這組輸入剛好相同；本實驗只合併結構上保證相同的 G/H 係數。

## 3. 三種 plan，分開看兩項改善

| Plan | 係數預計算 | 保存的係數 | 向量求值 |
|---|---|---|---|
| `packed` | 原本通用展開 | 完整 $3^n$ 個 | 原本 recursive / iterative |
| `expanded` | G/H 只算一次，再複製到完整排列 | 完整 $3^n$ 個 | **直接使用原本求值函式** |
| `compact` | G/H 只算一次 | $(3^n+1)/2$ 個（circulant） | 共用同一份係數的 recursive / iterative |

expanded 是消融實驗：先驗證只減少預計算的效果。它仍有複製成本，也沒有減少常駐係數。

compact 再減少儲存，額外改變取用係數的方式。兩項因素不能混為一談。一般 Toeplitz 的 expanded/compact 都回到完整係數排列，沒有 G/H 共享。

### 預計算：沿著共享 C 逐層縮小

`SharedPlan::prepare` 使用迴圈，每一層：

1. 將當層 F 的 Toeplitz 係數編譯到輸出陣列。
2. 將 circulant 第一欄的左右兩半 XOR，得到 C 的第一欄，只計算一次。
3. 尺寸除以二，繼續處理同一個 C，直到剩下一個 scalar。

compact 的排列為

```text
[ F(N/2) 的完整係數 | F(N/4) 的完整係數 | ... | F(1) | 最後的 C scalar ]
```

expanded 先建立相同的共享內容，再由小到大複製 G/H 對應區塊，還原既有完整 leaf order。複製過程不重新計算係數 XOR。

### Recursive：兩次呼叫傳同一份係數

對一個 circulant 節點，F 使用自己的完整 Toeplitz 係數區塊；G、H 都傳入緊接在 F 後面的相同 suffix pointer，但分別傳入 $B_1$、$B_0$。它們依序運算，沿用同一塊暫存空間，再與 F 合併。

這裡沒有保留整棵節點樹，也沒有把同一個 G/H 結果誤用兩次。最底層 2×2 直接融合計算，G/H 的 scalar coefficient 只存一個。

### Iterative：向量仍完整展開，係數按共享區塊使用

`shared_gh_detail::iterative` 的向量展開與收合保持原本順序：

```text
展開：(L,R) -> (L XOR R, R, L)
乘法：各 product slot 使用對應的係數
收合：(F,G,H) -> (F XOR G, F XOR H)
```

只有中間的係數取用改成 `multiply_compact`。用三進位路徑表示 F/G/H 分別為 0/1/2：連續走 d 層 G/H 的 $2^d$ 個 prefix 都共用同一個下一層 F 係數區塊。程式逐層列舉這些 prefix，將同一份係數作用在不同的 product 區域。

因此不需要長度 $3^n$ 的索引表，也沒有遞迴呼叫；只有幾個整數迴圈變數。但向量工作陣列仍有 $3^n$ 個位置。新存取順序包含更多分段和位址計算；它對快取與編譯器向量化的影響尚未單獨分析，不能只憑壓縮比例推論速度。

## 4. 數量與空間推導

令 $L=3^n$。原本通用 Toeplitz 係數預計算的 XOR 次數為

$$P_T(n)=3P_T(n-1)+2(2^n-1)=3\cdot3^n-4\cdot2^n+1,\quad P_T(0)=0.$$

circulant 共享版本只有一個大小一半的 Toeplitz F 與一個共享 C：

$$P_C(n)=P_T(n-1)+P_C(n-1)+2^{n-1}
=\frac{3\cdot3^n+3}{2}-3\cdot2^n+n,\quad P_C(0)=0.$$

常駐係數個數則為

$$S_C(n)=3^{n-1}+S_C(n-1)=\frac{3^n+1}{2},\quad S_C(0)=1.$$

| N | 原本係數個數 | compact 係數個數 | 少存的個數 |
|---:|---:|---:|---:|
| 2 | 3 | 2 | 1 |
| 4 | 9 | 5 | 4 |
| 8 | 27 | 14 | 13 |
| 16 | 81 | 41 | 40 |
| 64 | 729 | 365 | 364 |
| 1024 | 59049 | 29525 | 29524 |

每個係數是 1 byte。尺寸越大，省下的絕對數量越多；係數節省比例趨近 50%。預計算仍為 $\Theta(3^n)$，這是常數因子的改善。

向量求值的次數保持不變：一般情況有 $L$ 次 GF 乘法、$3(L-N)$ 次 XOR；unit-sum circulant 的 terminal coefficient 為 1，原本與新版本都省略同樣的 N 次乘法，剩下 $L-N$ 次。係數 XOR 計數不包含 unit-sum 合法性檢查的 XOR，也不把 GF 乘法內部位元操作當成額外 field additions；計時則包含實際執行的合法性檢查。

以下是目前實作的 **live heap payload**，包含 plan 係數、輸出和工作陣列，未包含輸入、物件本體、allocator metadata、call stack 或程序 RSS。對 $N\ge2$：

| 求值方法 | 原本完整係數 | circulant compact |
|---|---:|---:|
| Recursive | $L+N+(2N-4)$ | $(L+1)/2+N+(2N-4)$ |
| Iterative | $L+N+L$ | $(L+1)/2+N+L$ |
| Brute force | $N$（僅輸出） | 不適用 |

N=1 的 recursive 工作空間為 0，另行處理。recursive 的**暫存工作空間**為 O(N)，但加上預計算係數後，整個 plan 與求值的空間仍為 $\Theta(L)$。iterative 的完整向量工作陣列仍為 L，因此不能把係數減半稱為整體記憶體減半。

在 N=1024 circulant：係數從 59049 降至 29525 bytes；recursive live payload 從 62117 降至 32593 bytes（約 47.5%）；iterative 從 119122 降至 89598 bytes（約 24.8%）。本實驗 brute force 按需產生矩陣元素，沒有配置 N×N 矩陣，因此它的額外記憶體更小。

## 5. 如何使用

```cpp
#include "experiments/shared-gh/shared_matrix.hpp"
using namespace dynamic_matrix;

Vector a = {0x02, 0x01, 0x01, 0x03}; // first column
Vector b = {0x05, 0x06, 0x07, 0x08};
auto plan = SharedPlan::circulant(a, false, SharingStorage::compact);

auto recursive_result = plan.recursive(b);
auto iterative_result = plan.iterative(b);

// Reuse the plan, output, and workspace for changing input vectors.
Vector output(a.size());
Vector work(plan.iterative_workspace_bytes());
plan.iterative_into(b, output, work);
```

同一個 A 可跨多個 B 共用 plan；A 改變就需重新準備。`unit=true` 要求整個第一欄 XOR 等於 1。輸入大小必須為正的二次方；輸入、輸出、工作陣列不可 alias。

## 6. 比較方法與重現

每個矩陣類別（Toeplitz、circulant、unit-sum circulant）測 N=1..1024 的所有二次方。每個尺寸一個固定矩陣、16 個輪替輸入向量；所有變體使用相同輸入。正式計時前先與 brute force 比對結果，並逐個 phase 暖機三次。每個 phase 測 9 組、每組 64 次，每組內使用相同的輸入順序，每輪打亂 phase 順序。

為控制變因，**所有 plan 均使用 iterative preparation**；recursive/iterative 名稱只表示向量求值方法。所有實作使用同一個 `gf_mul` kernel。

- `prepare`：配置並建立 plan，含釋放；沒有向量運算。
- `apply`：plan 已準備，每次配置輸出與工作陣列，運算、checksum、釋放。
- `reuse`：plan、輸出、工作陣列事先配置，只測合法性檢查、運算、checksum；量測確認每次零 heap allocation。
- `cold`：每次重建 plan，再作一次配置型 apply，含 checksum 與釋放。這是 plan lifecycle 的名稱，沒有清除 CPU cache。

以每組的平均單次耗時作為一筆樣本，報告九筆樣本的中位數與 P25/P75。這不是每次呼叫的 latency percentile。預設共 3×11×23×9 = 6831 筆計時樣本。

記憶體在獨立 executable 中以 `new/delete` 追蹤 requested payload，與時間量測分開。CSV 另列預計算 peak、prepare+apply peak、vector operation counts、物件本體大小；後者不混入 live payload。時間測試關閉 operation counters 與 heap tracker。

### 建置

從 repository 根目錄，使用 C++17 compiler 或獨立的 CMake project：

```sh
cmake -S experiments/shared-gh -B build/shared-gh -DCMAKE_BUILD_TYPE=Release
cmake --build build/shared-gh --config Release
ctest --test-dir build/shared-gh -C Release --output-on-failure
```

單組態產生器的 executable 位於 `build/shared-gh`；Visual Studio 等多組態產生器可能在 `build/shared-gh/Release`。把實際資料夾傳給 runner。

本次 Windows 執行使用 Zig 0.13.0 的 Clang 18.1.6，命令如下（PowerShell，repository 根目錄）：

```powershell
$env:ZIG_GLOBAL_CACHE_DIR = Join-Path (Get-Location) '.tools\zig-cache'
foreach ($target in @('test', 'compare', 'memory')) {
    & '.\.tools\zig-windows-x86_64-0.13.0\zig.exe' c++ -std=c++17 -O3 -Wall -Wextra -Wpedantic "experiments/shared-gh/$target.cpp" -o "build/shared_gh_$target.exe"
    if ($LASTEXITCODE -ne 0) { throw "Compilation failed: $target" }
}
python experiments/shared-gh/run.py --bin-dir build --compiler-driver 'Zig 0.13.0 c++ (Clang 18.1.6)' '--compile-flags=-std=c++17 -O3 -Wall -Wextra -Wpedantic'
python experiments/shared-gh/report.py
```

runner 只依賴 Python standard library；畫圖需要 Matplotlib。程式會優先使用專案現有的 `.tools/plotting`，或使用 Python 環境已安裝的 Matplotlib。不同 compiler/flags 請在 runner 參數據實填寫，產生的執行檔也會記錄 SHA-256。

預設會重建此實驗的 `results`；若要保留多次量測：

```sh
python experiments/shared-gh/run.py --bin-dir build/shared-gh --output build/shared-gh-run2
python experiments/shared-gh/report.py --results build/shared-gh-run2
```

`metadata.json` 記錄平台、CPU identifier、compiler 訊息、seed、參數、來源與執行檔雜湊。量測前後確認算法來源未改變，report 產生前確認原始 CSV 雜湊一致。`summary.csv` 是由 raw CSV 重建，不會當成原始資料。

## 7. 驗證範圍與結論界線

- 全部 65536 組 byte 乘法，對照獨立 polynomial reduction oracle。
- N=1..1024、三種矩陣、每種三個矩陣、changing/zero inputs，驗證兩種儲存與兩種求值、配置型與重用型介面。
- 將 compact 每個對應係數與 baseline 的全部 leaf coefficient 比對。
- 實際 instrument 預計算 XOR，對照 recurrence 與 closed form；求值 `Counts` 使用公式彙總，非逐個乘法 instrument。
- N≤32 另外使用獨立 GF oracle 做 dense multiplication；重用專案 72 組 fixture。
- 工作陣列尾端 guard、輸入/alias/大小錯誤檢查；231 組記憶體紀錄確認 retained、額外配置與 peak，以及全部 reuse 路徑零 heap allocation。

本次沒有 CPU affinity、鎖頻或隔離其他程序；每個尺寸只有一個計時用矩陣。結果只描述這組實作與環境，不能保證每個尺寸都單調加速。由於 compact 額外改變係數取用，速度差異不能只歸因於 cache、SIMD 或單一因素，這些需要另一個實驗分辨。

目前 expanded 適合保留原本求值速度並縮短準備時間；compact 適合降低常駐係數與記憶體需求。要講述這次貢獻，可以說「辨認並共享 circulant 子問題的相同係數，實際減少重複預計算與儲存，並用消融實驗量出時間與記憶體取捨」，不把它稱為所有版本都更快或已證明全域最佳。
