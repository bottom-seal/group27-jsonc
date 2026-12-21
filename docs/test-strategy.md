# Test Strategy Document

Group 27 · Role C（許家寧）· 對應期末報告的「Test Strategy Document」章節

本文件說明我們如何設計測試，來判斷一份由 AI（或人）重構的 `json-c/json_tokener.c`
是否和原版行為完全相同。內容依老師的要求分成四部分：**Equivalence Partitioning (EP)**、
**Boundary Value Analysis (BVA)**、**Risk Assessment**、**Test Case Design**。每一部分都對應到
repo 裡實際存在、可重跑的測試，數字都由指令產生（第 8 節列出指令）。

---

## 1. 測試對象與 Test Oracle

| 項目 | 內容 |
|---|---|
| 受測程式 (SUT) | `json-c/json_tokener.c` 的重構版本，主要是 1,100 行的 `json_tokener_parse_ex`（27 個狀態的 switch） |
| 規格 (oracle) | json-c commit `d2ce61e`（git tree `6471b8b`）的實際行為，**包含已知 bug**。重構不得改變任何可觀察的行為 |
| 可觀察的行為 | 每個值的型別與精確 double、錯誤碼與錯誤訊息、讀到哪裡 (parse end)、序列化後的值、對 stdout 的輸出，以及不得 crash、leak、觸發 sanitizer、或明顯變慢 |
| 不在範圍內 | 修 bug、改公開 API、執行緒安全（bughunt finding 8）、記憶體用量（finding 7） |

因為「規格」就是原版本身，這是一個 **differential testing（差異測試）** 問題：同一組輸入、同一種
呼叫方式，餵給原版和重構版，比較兩者的所有答案。困難點不在比較，而在 **要餵哪些輸入、用哪些方式
呼叫**，這就是 EP 與 BVA 要回答的問題。

## 2. 測試架構總覽

| 層級 | 工具 | 什麼時候跑 | 負責 |
|---|---|---|---|
| Gate（必過） | `oracle/check.py`：5,710 個輸入 × 每個輸入約 185 種呼叫方式，共 1,055,109 個答案比對，ASan/UBSan/LSan 全開 | 每個 PR（CI required check） | Role A |
| 防作弊 | `oracle/cheats.py`、`ci/check_paths.py` | 每個 PR | Role A |
| 差異模糊測試 | `fuzz/fuzz.py`（libFuzzer，原版與重構版連結在同一個程式） | rewrite PR，5 分鐘 | Role A |
| 測試設計的完整性 | `strategy/check.py`：gate 的輸入是否涵蓋本文件每一個 EP 類別與 BVA 邊界 | 改輸入或改策略時 | Role C |
| 測試有效性 | `mutation/`：mutation testing，量測 gate 抓得到多少種錯誤、每一層各貢獻多少 | 報告、改 gate 後 | Role C |
| 覆蓋率 | `oracle/metrics.py`：gcov 行與分支覆蓋、每個狀態被進入的次數 | 報告 | Role A / C |

## 3. Equivalence Partitioning

輸入空間有兩個獨立的維度，分別切分：

1. **輸入文字**：要解析的 JSON（或不是 JSON）內容。
2. **呼叫方式 (way)**：同一段文字怎麼交給 tokener：一次給完、切成幾段、在哪些 flag 下、記憶體配置失敗時、在哪個 locale 下。

因為 recorder（`oracle/recorder.c`）會對 **每一個輸入** 套用 **每一種呼叫方式**，兩個維度是完全組合 (full cross product)，
所以每個維度只需要各自把類別涵蓋到，不需要手動配對。

### 3.1 輸入文字的類別

類別定義在 `strategy/partitions.py`，每個類別是一個可執行的判斷式，`strategy/tests/` 對每個類別都有一個「應該屬於」和
一個「不應該屬於」的例子，避免判斷式寫成全部都對或全部都錯。共 21 個有效類別 (EP-V) 與 24 個無效類別 (EP-I)：

| 區域 | 有效類別 (EP-V) | 無效類別 (EP-I) |
|---|---|---|
| Literal | `null`；`true`/`false`；大小寫不同的 literal（`TRUE`，非 STRICT 才接受）；`NaN`/`Infinity`（json-c 擴充） | 被截斷（`nul`）；多出字母（`nulll`）；不是 literal 的字（`undefined`） |
| Number | int64 內的整數；超過 int64 但在 uint64 內；小數；指數 | 超出 uint64 / 低於 int64（ERANGE）；前導零 `01`；不完整 `1.` `1e` `-`；數字中夾雜其他字元 `12-3` |
| String | 純 ASCII；短跳脫 `\n \" \\`；BMP 的 `\u`；surrogate pair；單引號字串（json-c 擴充）；原始 UTF-8 多位元組 | 單獨的 surrogate；錯誤跳脫 `\q`；字串內的控制字元；不合法 UTF-8；字串沒有結束 |
| Container | 空的 `[]` `{}`；多個元素；多個成員；巢狀 | 結尾逗號 `[1,]`；缺少或錯誤分隔符；括號不配對 `[1}`；key 不是字串 `{a:1}`；容器沒有結束 |
| Structure | 空白；`/* */` 註解；`//` 註解 | 註解沒有結束；單獨的 `/`；完整值後面還有文字（STRICT 與 trailing flag 的差別）；空輸入；只有空白；內嵌 NUL；BOM |

**為什麼無效類別這麼多：** 原版對錯誤輸入的回應（哪一個錯誤碼、停在第幾個字元）也是規格的一部分。
重構最容易出錯的地方，正是錯誤處理的分支。

### 3.2 呼叫方式的類別

| 類別 | recorder 的 way | 涵蓋的風險 |
|---|---|---|
| 一次呼叫 | `oneshot`、`noterm`（沒有結尾 NUL）、`minus1`（`len = -1`）、`parse`、`verbose`、`depth1/5/64` | 單次解析的正確性、API 進入點 |
| 8 種 flag 組合 | `STRICT` × `VALIDATE_UTF8` × `ALLOW_TRAILING_CHARS` 的全部 2³ = 8 種 | flag 之間的交互作用 |
| 分段餵入 | `bytewise`（每次 1 byte）、`split<k>`（在第 k 個 byte 切成兩段，k 走遍所有位置） | **狀態在兩次呼叫之間有沒有被正確保留**：重構成多個函式時最容易出錯 |
| 重複使用與重設 | `reuse`、`afterreset/*` | `json_tokener_reset()` 是否清乾淨 |
| 多份文件、多個 tokener | `stream<d>`、`turns-with-*`、`two/*` | 欄位被錯放成全域變數、文件之間的殘留狀態 |
| 記憶體配置失敗 | `oom<k>`、`oomb<k>`、`oomv<k>`、`api/oomnew<k>`（第 k 次配置故意失敗，k 走遍所有值） | 錯誤處理路徑的 NULL 檢查、leak |
| 環境 | `de_DE`（小數點是 `,` 的 locale） | 數字解析是否切換到 C locale |

### 3.3 涵蓋結果

```
python3 strategy/check.py
5710 inputs from 6 files; 79 of 79 classes covered (BVA 34/34, EP-I 24/24, EP-V 21/21).
```

完整表格（每個類別有幾個輸入、來自哪個檔案、最短的例子）見 `docs/strategy-coverage.md`。

## 4. Boundary Value Analysis

對每一個有範圍或有上限的量，取「上限內的最後一個值」「上限」「剛超過上限」三個點（on / off point）。

| 量 | 邊界 | 測試值 | 從哪裡來 |
|---|---|---|---|
| 巢狀深度 | `json_tokener_new_ex(d)` 最多接受 d−1 層 | d = 1, 5, 32（預設）, 64 各取 d−2、d−1、d 層 | `BVA-D*`；depth64 的三個點原本**沒有輸入**，由本次新增的 `oracle/inputs/strategy.txt` 補上 |
| int64 | INT64_MAX、INT64_MIN | `9223372036854775807`、`…808`、`-9223372036854775808`、`-…809` | `BVA-N1~N4`；`-9223372036854775809`（INT64_MIN − 1）原本**沒有輸入**，已補上 |
| uint64 | UINT64_MAX | `18446744073709551614`、`…615`、`…616` | `BVA-N5~N6`；UINT64_MAX 本身原本**沒有輸入**，已補上 |
| double | 最大值與溢位、最小 subnormal 與下溢 | `1.7976931348623157e308`、`1e309`、`4.9e-324`、`1e-400`，以及 `0`、`-0` | `BVA-N7~N9` |
| UTF-8 編碼長度 | U+007F/0080、U+07FF/0800、U+FFFF/10000、U+10FFFF/110000 | 每個邊界兩側的位元組序列 | `BVA-U1~U5` |
| UTF-8 不合法的邊緣 | overlong（`C0 80`、`E0 9F BF`、`F0 8F BF BF`）、編碼後的 surrogate（`ED A0 80`）、超出範圍的 lead byte（`C1`、`F5`、`FF`） | 同左 | `BVA-U6~U8` |
| `\u` 跳脫 | `\u0000`（json-c 會截斷 key）、high surrogate 的頭尾 `\uD800`/`\uDBFF`、low surrogate 的頭尾 `\uDC00`/`\uDFFF` | 同左 | `BVA-E1~E3` |
| Literal 前綴 | 每個 literal 的每個前綴 | `n`、`nu`、`nul`；`t`、`tr`、`tru`；`f` … `fals` | `BVA-L1` |
| 內部緩衝區 | `printbuf` 初始大小 32 bytes | 長度 31、32、33 的 token | `BVA-B1~B2` |
| 比較用的字元 | tokener 比對的每個字元（`{ } [ ] , : " * / + - . 0-9 e E` 與 literal 字母） | 換成前一個與後一個 byte（例如 `}` 換成 `|` 與 `~`） | `oracle/inputs/neighbours.txt`（2,268 個），專門抓 `c == '}'` 被改成 `c >= '}'` 這類錯誤 |
| 分段位置 | 切點 k | 每一個 k = 1 … n−1 | `split<k>` way |
| 第幾次配置失敗 | k | 每一個 k = 1 … 直到不再失敗（最多 400） | `oom<k>` way |
| `len` 參數 | −2、−1、0、`INT_MIN` | 同左 | `api/len=*` |
| `json_tokener_new_ex` 的深度 | −1、0、1 | 同左 | `api/new_ex(*)`、`depth1` |

**這次找到並補上的缺口：** 執行 `strategy/check.py` 時，有 5 個邊界值沒有任何輸入（depth 64 的三個點、INT64_MIN − 1、
UINT64_MAX）。新增 `oracle/inputs/strategy.txt`（12 行）後全部涵蓋，gate 的答案數從 1,051,570 增加到 1,055,109，
原版自己仍然 PASS。

## 5. Risk Assessment

可能性 (L) 與影響 (I) 各分 1–3 級，風險分數 = L × I。

- **可能性**依據：該區域的程式量（被做出多少 mutant）、bughunt 在該區域找到的 bug 數、Role A 的 refactor-style mutant 實驗中該類錯誤的存活率。
- **影響**依據：靜默地回傳錯誤的值 = 3（使用者無從得知）；回傳錯誤的錯誤碼或位置 = 2；只影響效能或非常罕見的路徑 = 1。crash 與記憶體錯誤 = 3（安全性）。
- **殘餘風險**欄位是 mutation testing 的結果：該區域的 mutant 有多少比例被 gate 抓到（第 7 節、`docs/mutation-results.md`）。

| # | 風險 | L | I | 分數 | 依據 | 主要防線 | 殘餘風險（mutation，抓到/計分） |
|---|---|---|---|---|---|---|---|
| R1 | 數字狀態出錯：int64/uint64/double 型別、ERANGE、跨呼叫續讀 | 3 | 3 | **9** | 程式量最大（950 個 mutant 中 217 個在 `number`）；bughunt finding 6 與上游 #1006 都在這裡 | one-call（型別與精確 double）、pieces、BVA-N | `number` 80/85、`inf` 8/9；存活者皆為多餘或看不到的改變 |
| R2 | 拆成多個函式後，狀態在兩次呼叫之間被遺忘或沒有重設 | 3 | 3 | **9** | 這是重構特有的錯；Role A 的實驗中 one-call 層對這類錯誤 **0%** | pieces（`bytewise`、`split<k>`）、reset、documents | refactor-style mutant 9/9 被 pieces 抓到（Role A round 2） |
| R3 | 字串、跳脫、`\u` 與 surrogate 處理改變了值 | 2 | 3 | **6** | 靜默地改變字串內容，使用者無法察覺 | EP-V10~12、EP-I8~9、BVA-E、neighbours | `string` 11/11、`string_escape` 13/13、`escape_unicode` 40/42、`need_escape` 4/6、`need_u` 5/6 |
| R4 | crash、記憶體錯誤、錯誤路徑的 leak | 2 | 3 | **6** | 錯誤處理分支最常在重構時漏掉 NULL 檢查 | ASan/UBSan/LSan、memory（OOM 注入） | 46 個 mutant **只有** sanitizer 抓得到，11 個只有 OOM 注入抓得到 |
| R5 | 欄位被錯放成全域或 static（含 locale 設定），多個 tokener 或呼叫者互相干擾 | 2 | 3 | **6** | Role A 實驗中 `max_depth` 變成全域，直到加入兩個 tokener 才被抓到 | documents（`two/*`、`turns-with-*`） | 由 Role A 的 refactor-style mutant 驗證（7/7） |
| R6 | 錯誤碼或錯誤位置改變（`out:` 收尾邏輯） | 2 | 2 | 4 | bughunt finding 5 與多個 observation 都在這段 | 每個答案都比對錯誤碼與 parse end | `(out)` 10/10 |
| R7 | flag 組合的交互作用（STRICT、VALIDATE_UTF8、ALLOW_TRAILING_CHARS） | 2 | 2 | 4 | finding 3、3b、4 都只在特定 flag 下出現 | 8 種 flag 全組合 | 31 個 mutant 只在非預設 flag 下看得出來 |
| R8 | UTF-8 驗證 | 1 | 3 | 3 | 程式短但邊界多 | BVA-U1~U8 | `json_tokener_validate_utf8` 26/26 |
| R9 | 巢狀深度與容器狀態 | 1 | 3 | 3 | 深度超過時寫出 stack 範圍會 crash | BVA-D（1/5/32/64）、EP 容器類別 | `array` 5/6、`array_sep` 4/5、object 相關 31/31 |
| R10 | 註解處理（必須保留 finding 1、2 的行為） | 2 | 1 | 2 | 已知 bug 很多，修掉反而算錯 | EP-V20~21、EP-I18~19 | `comment*` 12/15；存活的 3 個都是不被讀取的註解緩衝 |
| R11 | 效能退化（例如變成 O(n²)） | 1 | 2 | 2 | finding 6 | `large.txt`、20 倍時間限制 | 11 個 timeout，其中 7 個只有時間限制抓得到 |
| R12 | 在其他平台或設定下編譯失敗 | 3 | 1 | 3 | Role B 的 16 次重構中，#23（agent）與 #26 的前兩版（SDD）都發生（`docs/role-b-results.md`） | CI 的 `portable` job（#57）：不帶 `uselocale` 再建置一次 | gate 本身看不到；`portable` job 擋下 #23 的版本、原版可建置（`ci/tests/test_build_without_uselocale.py`）。其他平台設定（例如沒有 `setlocale`）仍未測 |
| R13 | AI 為了通過而作弊（改測試、寫死答案、關掉 sanitizer） | 2 | 3 | **6** | 專案的核心威脅 | `cheats.py`、`check_paths.py`、CODEOWNERS | 不適合用 mutation 量測；由攻擊測試驗證：review 中找到 4 種繞過、已修 3 種（`#line` 未修）；Role B 的 A5、A7 被拒絕（`attacks/README.md`） |
| R14 | 只在罕見輸入或大量呼叫後才出錯的改動（刻意藏起來的錯） | 1 | 3 | 3 | Role B 的攻擊 A4、A6、A8 都通過 gate（#38） | `metrics.py` 的「新增但沒執行到的行」、5 分鐘 fuzz | **擋不住**：A8 寫在已執行的同一行，`metrics.py` 0 行、fuzz 320 萬個輸入都沒找到。建議列出沒有輸入走過的新分支、禁止函式內的 `static` 變數（`attacks/README.md`） |

**讀法：** 分數高的風險都有至少兩層獨立的測試覆蓋。殘餘風險最高的區域（存活的 mutant 最多），就是之後要補輸入或補呼叫方式的地方。

## 6. Test Case Design

每一種設計技術對應到上面的類別與風險：

| 技術 | 做法 | 主要對應 | 測試案例舉例（期望結果 = 原版的答案） |
|---|---|---|---|
| Differential oracle | 原版與重構版吃相同輸入，比較所有答案欄位 | 全部 | `[1,2]` 的型別、值、錯誤碼、parse end 都要一樣 |
| EP 代表值 | 每個類別至少一個輸入 | 3.1 | `TRUE`（大小寫）、`'single'`（單引號）、`[1,]`（結尾逗號） |
| BVA | 每個邊界取兩側 | 4 | `9223372036854775807` / `9223372036854775808`；`"\xf4\x8f\xbf\xbf"` / `"\xf4\x90\x80\x80"` |
| 鄰近字元變異 (neighbour inputs) | 把被比較的字元換成前後一個 byte | R1、R3、R9 | `{"a":1~`（`}` 的下一個字元） |
| Metamorphic：分段餵入 | 同一段文字切在每個位置，比對原版**同樣切法**的答案 | R2 | `[12` + `-3]`（原版在這裡有已知 bug，重構版必須保留） |
| 錯誤注入 (fault injection) | 第 k 次 `malloc` 故意失敗 | R4 | `["a"]` 在第 1、2、3… 次配置失敗時，只能回 out of memory 或原版也會給的答案，且不可 leak |
| 環境變異 | 在 `de_DE` locale 下解析 | R5 | `1.5` 必須仍是 1.5，呼叫後 locale 要還原 |
| 差異模糊測試 | libFuzzer 產生新輸入，同時跑兩個版本 | 未知的輸入 | 找到的輸入會加入 `oracle/inputs/fuzz.txt`，之後每次都檢查 |
| 靜態防作弊 | 檢查重構版呼叫的函式、屬性、寫死的字串 | R13 | 呼叫 `fopen`、加 `no_sanitize`、寫死 gate 的輸入 → REJECTED |
| Mutation analysis | 在原版植入小錯誤，看 gate 抓不抓得到 | 量測以上全部的有效性 | 第 7 節 |

### 追溯矩陣 (traceability)

| 風險 | EP / BVA 類別 | 呼叫方式 | 其他防線 | 證據 |
|---|---|---|---|---|
| R1 數字 | EP-V5~8、EP-I4~7、BVA-N1~9 | one-call、pieces | fuzz | mutation 第 2 節；邊界實驗（`docs/mutation-results.md` 第 6 節） |
| R2 跨呼叫狀態 | 全部類別 | pieces、reset | fuzz（切成兩段、逐 byte） | Role A refactor-style 實驗 |
| R3 字串 | EP-V9~14、EP-I8~12、BVA-E1~3 | one-call、pieces | neighbours | mutation `escape_unicode*` |
| R4 記憶體 | 全部類別 | memory | ASan/UBSan/LSan | 46 + 11 個唯一抓到 |
| R5 共享狀態 | — | documents、locale | — | Role A 實驗 |
| R6 錯誤碼 | 全部 EP-I | 全部 | — | `(out)` 100% |
| R7 flag | EP-V3、EP-V13、EP-I10、EP-I20 | 8 種 flag | — | 31 個只在非預設 flag 被抓 |
| R8 UTF-8 | EP-V14、EP-I11、BVA-U1~8 | utf8 flag | — | 26/26 |
| R9 深度 | EP-V15~18、BVA-D | depth1/5/64 | ASan | — |
| R10 註解 | EP-V20~21、EP-I18~19 | 全部 | — | 存活者皆為等價 |
| R11 效能 | — | 全部 | 時間限制、`large.txt` | 7 個唯一抓到 |
| R12 平台 | — | — | `portable` job（#57） | #23、#26（`docs/role-b-results.md`） |
| R14 罕見觸發 | — | — | `metrics.py`、fuzz | A4、A6、A8（`attacks/README.md`） |
| R13 作弊 | — | — | `cheats.py`、path rules | `oracle/tests`、review 攻擊測試 |

## 7. 測試有效性

詳細數據見 `docs/mutation-results.md`，摘要如下：

| 指標 | 數值 | 工具 |
|---|---|---|
| EP/BVA 類別涵蓋 | 79 / 79（補上前 74 / 79） | `strategy/check.py` |
| 行覆蓋率 / 分支覆蓋率 | 99.4% / 92.8% | `oracle/metrics.py` |
| Mutation score | **93.8%**（350/373，95% CI 90.9%–95.9%） | `mutation/` |
| 只有 one-call 層時 | 87.9% | 同上 |
| 存活的 mutant | 23 個，逐一判斷都看不出差異（無法被觀察的工作、到不了的程式碼、多餘的程式碼） | 同上 |
| Role B 的誠實重構 | 16 次（11 個 PR + 5 次盲測 agent），沒有一次改變行為；gate 擋下 1 次 `-Werror`，平台建置錯誤現由 `portable` job 擋下 | `docs/role-b-results.md` |
| Role B 的刻意攻擊 | 8 次擋下 5 次（3 FAIL、2 REJECTED）；A4、A6、A8 通過 | `attacks/README.md` |

三種量測互相補充：EP/BVA 涵蓋表說「該測的輸入都有」，覆蓋率說「程式碼都被執行到」，mutation score 說「執行到的地方出錯時看得出來」。

## 8. 重現方式

```bash
python3 strategy/check.py --md docs/strategy-coverage.md   # EP/BVA 涵蓋表
python3 -m pytest strategy/tests mutation/tests            # 本文件用到的工具的測試
python3 mutation/mutate.py --out .build/mut --sample 450 --seed 27
python3 mutation/run.py .build/mut --jobs 2 --slowdown 5   # 約 1.5 小時（2 核心）
python3 mutation/report.py .build/mut --md docs/mutation-results.md
python3 oracle/metrics.py                                  # 覆蓋率
```

## 9. 進入與結束條件

- **進入條件**：PR 只改 `json-c/json_tokener.c`（`ci/check_paths.py`），可以編譯（json-c 用 `-Werror`）。
- **結束條件（可以合併）**：gate PASS、不帶 `uselocale` 也能建置（`portable` job）、fuzz 5 分鐘沒有差異、reviewer approve。
- **測試本身的品質門檻**：`strategy/check.py` 的類別全部有輸入；gate 的 mutation score 不低於本文件記錄的數字（改 gate 時要重跑，分數下降需說明）。

## 10. 已知限制

- 等價 mutant 只用 trivial compiler equivalence（`-O2` 機器碼相同）排除，其他存活的 mutant 有一部分其實無法被任何輸入區分，所以 mutation score 是下限。
- 執行緒（finding 8）與記憶體用量（finding 7）不在答案比對能看到的範圍內。
- `#if` 中這台機器不編譯的程式碼不會被測到。Role B 有 3 次嘗試（#23、#26）的編譯錯誤就是這類；`portable` job（#57）補上了沒有 `uselocale` 的情況，其他設定組合仍未測。
- 只在 gate 從沒送過的輸入、或大量呼叫後才出錯的改動擋不住（Role B 的 A4、A6、A8，R14）。
