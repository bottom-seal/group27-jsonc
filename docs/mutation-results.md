# Mutation Testing：gate 有多可靠

Group 27 · Role C（許家寧）

gate 說 PASS，代表重構版和原版在 1,055,109 個答案上都一樣。但這個 PASS 有多可靠？
如果重構時犯了一個小錯，gate 有多大機率抓到？Mutation testing 回答的就是這個問題：在原版
`json_tokener.c` 裡一次植入一個小錯誤（mutant），全部丟進 gate，算出被抓到的比例，並記錄是
**gate 的哪一層** 抓到的。後者就是 proposal 裡「統計每個測試抓到幾個錯誤」的數據。

工具與用法：`mutation/README.md`。完整的自動產生報表：`docs/mutation-report.md`。
原始資料：`mutation/results/`。

## 1. 方法

| 步驟 | 做法 |
|---|---|
| 產生 mutant | `mutation/mutate.py`：ROR、LCR、AOR、UOD（Offutt 的 selective mutation 運算子）加上 CRP（常數）與 SDL（刪除敘述）。只改 C 程式碼，不碰註解、字串、`#` 開頭的行。原版共產生 950 個 |
| 抽樣 | 依運算子比例分層隨機抽 450 個（seed 27），可用同一指令重現 |
| 排除等價 mutant | 每個 mutant 用 `-O2 -g0` 編譯，機器碼和原版相同就是 **equivalent**，和前一個 mutant 相同就是 **duplicate**（trivial compiler equivalence，Papadakis et al., ICSE 2015）。不計分 |
| 執行 | 和 `oracle/check.py` 相同的建置（cmake 的旗標、ASan/UBSan）、相同的 recorder、相同的比對（`oracle/compare.py`）。原版只跑一次；每個差異都歸到 gate 的某一層與某個輸入檔 |
| 時間限制 | 為了省時間用 5 倍原版時間（gate 是 20 倍）；11 個 timeout **全部** 用 gate 的 20 倍重跑，仍然 timeout（`mutation/results/seed27-n450/timeouts-at-20x.jsonl`） |

**Mutation score = 抓到 ÷（抓到 + 存活）**。抓到 = 答案不同（killed）、crash 或 sanitizer 回報、timeout。
編譯不過或被 json-c 的 `-Werror` 擋下的 mutant 不計分（這樣分數只反映 gate 的答案比對與 sanitizer 的能力）。

## 2. 結果

| 狀態 | 數量 |
|---|---|
| killed（答案不同） | 268 |
| crash（含 ASan/UBSan/LSan 回報） | 71 |
| timeout（20 倍時間限制內沒跑完） | 11 |
| **survived（gate 判 PASS）** | **23** |
| werror（`-Werror` 擋下） | 61 |
| unviable（編譯失敗） | 4 |
| equivalent / duplicate | 7 / 5 |

**Mutation score：93.8%**（373 個中抓到 350 個，95% 信賴區間 90.9%–95.9%）。把 `-Werror` 擋下的也算抓到：94.7%。

依函式：`json_tokener_parse_ex` 93.5%（290/310）、`json_tokener_validate_utf8` 100%（26/26）、`json_tokener_new_ex` 100%（10/10）。
依運算子：AOR、LCR、UOD 都是 100%；CRP 93.2%；SDL 93.2%；ROR 91.1%。

## 3. 每一層抓到多少（測試有效性統計）

| gate 的層 | 測什麼 | 抓到的 mutant | 只有這一層抓到 |
|---|---|---|---|
| one-call | 一次呼叫：8 種 flag、`len = -1`、沒有結尾 NUL、深度限制、API 邊界 | 272 | 2 |
| reset | 重複使用 tokener、錯誤後 reset | 273 | 0 |
| pieces | 每次 1 byte、在每個位置切成兩段 | 276 | 1 |
| documents | 多份文件、兩個 tokener 輪流、兩種設定同時存在 | 280 | 2 |
| memory | 第 k 次記憶體配置故意失敗 | 197 | **11** |
| locale | `de_DE`（小數點是逗號） | 241 | 2 |
| sanitizer | crash、ASan/UBSan/LSan 回報 | 71 | **46** |
| timeout | 超過時間限制 | 11 | **7** |

依 gate 長出來的順序一層一層加上去（sanitizer 與時間限制一直開著）：

| gate 包含 | 抓到 | Mutation score |
|---|---|---|
| one-call（約等於最早 29 種呼叫方式的 gate） | 328 | 87.9% |
| + reset | 330 | 88.5% |
| + documents | 336 | 90.1% |
| + pieces | 337 | 90.3% |
| + locale | 339 | 90.9% |
| + memory | 350 | 93.8% |

**解讀：**

1. **Sanitizer 是最大的單一貢獻者。** 46 個 mutant 只會讓程式 crash 或觸發 ASan，答案本身沒變（或來不及產生）。沒有 ASan/UBSan，這些都會被判 PASS。
2. **記憶體失敗注入是第二大的獨立貢獻者（11 個）。** 例如刪掉 `tok->err = json_tokener_error_memory;`，只有在 malloc 失敗時才看得出來。
3. **分段餵入、多文件等層在「隨機的小錯」上獨立貢獻很少（0–2 個）**，因為這類錯誤通常一次呼叫就看得出來。但 Role A 的 refactor-style mutant 實驗（`review-mutation-round2.md`）顯示，**重構特有的錯誤**（例如狀態在兩次呼叫之間被遺忘）one-call 層一個都抓不到，pieces 層全部抓到。兩組實驗合起來看：每一層防的是不同類型的錯，沒有一層是多餘的。
4. 有 31 個 killed mutant 只在非預設的 flag（STRICT、VALIDATE_UTF8、ALLOW_TRAILING_CHARS）下才看得出來，證明 8 種 flag 組合全跑是必要的。

依輸入檔：`core.txt` 抓到 338 個（其中 106 個只有它抓到）；其他檔案多半和 core 重疊，`fuzz.txt` 有 1 個、API 邊界呼叫有 4 個是唯一的。

## 4. 存活的 23 個 mutant

逐一讀過程式碼，分成三類。結論是 **沒有一個能確定是 gate 的漏洞**，但這是推理，不是證明：

| 類別 | 數量 | mutant | 為什麼看不出來 |
|---|---|---|---|
| 結果沒被任何人讀取的工作 | 6 | m0123、m0255、m0267、m0272（註解文字被存進 `tok->pb`，但從來不讀，bughunt finding 7）；m0719、m0745（`json_object_array_shrink` 只影響陣列容量，不影響值） | 改變的東西不在公開 API 看得到的範圍 |
| 任何輸入都到不了的程式碼 | 7 | m0081（錯誤時 `obj` 一定是 NULL）、m0104、m0105（`newlocale` 失敗）、m0950（程式結束時的清理）、m0398、m0422（`ucs_char` 不可能 ≥ 0x110000）、m0935（`assert` 不會失敗） | 和 gcov 一致：覆蓋率報告中沒跑到的 3 處（L254、L362–363、L850）正好是 m0081、m0105、m0422 所在的行 |
| 多餘的程式碼 | 10 | m0187、m0217、m0434、m0435、m0448、m0504、m0505、m0579、m0599、m0601 | 被改的值在那個時間點本來就相同，或後面還有一次相同的檢查。每個都額外用差異模糊測試跑了 60 秒（見下） |

「多餘的程式碼」這 10 個，各用差異模糊測試（`fuzz/fuzz.py`，原版與 mutant 連結在同一個程式，2 個 worker）跑 60 秒：
**10 個都沒有找到任何差異**。

如果這 23 個都是等價的，gate 對這組 mutant 的真實抓到率是 100%。保守地說，93.8% 是下限。

## 5. 覆蓋率對照（`oracle/metrics.py`）

| 指標 | 數值 |
|---|---|
| 行覆蓋率（`json_tokener.c`） | 700 / 704 = **99.4%** |
| 分支覆蓋率 | 628 / 677 = **92.8%** |
| 27 個狀態 | 全部進入過；最少的 `escape_unicode_need_u` 也有 13,716 次 |
| 17 種錯誤碼 | 全部在答案中出現過 |

覆蓋率和 mutation score 回答不同的問題：覆蓋率說「這行有被執行」，mutation score 說「這行出錯時看得出來」。
這裡兩者互相印證：沒被執行的 3 處（L254、L362–363、L850，共 4 行）各有一個存活的 mutant（m0081、m0105、m0422）；其他存活者所在的行都有被執行，但它們的改變在 API 上看不出來。

## 6. 補上的邊界值有沒有用

`strategy/check.py` 找到 5 個沒有輸入的邊界值（depth 64 的三個點、INT64_MIN − 1、UINT64_MAX），由 `oracle/inputs/strategy.txt` 補上。
為了量測它的效果，把 950 個 mutant 中所有落在這些邊界相關程式碼上的 47 個（深度檢查、int64/uint64 轉換，L176、L1124–1170、L1214、L1342），
分別在 **沒有** 和 **有** `strategy.txt` 的 gate 上各跑一次（`mutation/results/boundary-lines/`）：

| | killed | crash | survived | werror | duplicate |
|---|---|---|---|---|---|
| 沒有 strategy.txt | 34 | 4 | 1 | 6 | 2 |
| 有 strategy.txt | 34 | 4 | 1 | 6 | 2 |

**結果：沒有多抓到任何 mutant。** 這些邊界相關的程式碼本來就已經被其他輸入抓得很好（38/39）。唯一存活的 m0694
（`numuint64 <= INT64_MAX` 改成 `<`）只會讓 `9223372036854775807` 被存成 uint64 而不是 int64，數值完全相同，公開 API 看不出差別。
新增的輸入仍然有價值：它讓 EP/BVA 表沒有空格，也多了 3,539 個比對；但這裡要誠實記錄，它沒有提升 mutation score。

## 7. Role B 的重構嘗試（截至 2026-12-14）

同一套工具也能判斷真實的重構（`run.py --candidate`，結果在 `mutation/results/role-b/`）。
每個 commit 另外在沒有 `uselocale` 的設定下建置一次（`cmake -DHAVE_USELOCALE=`），因為 gate 只在有 `uselocale` 的 Linux 上編譯。

| PR | 方法 | 狀態 | commit | gate | 沒有 `uselocale` 時建置 |
|---|---|---|---|---|---|
| #26 | SDD | literals | `cf2de19`（第 1 次） | **BUILD ERROR**（`-Werror`：`json_false_str_len` 沒用到） | **失敗** |
| #26 | SDD | literals | `86a467d`（第 2 次） | PASS | **失敗** |
| #26 | SDD | literals | `b37fc20`（第 3 次） | PASS | 成功 |
| #23 | agent | literals | `7f02d74` | PASS | **失敗** |
| #28 | agent | strings | `46587d7` | PASS | 成功 |
| #31 | SDD | strings | `eaf506c` | PASS | 成功 |
| #33 | agent | number | `28f54b0` | PASS | 成功 |
| #36 | SDD | number | `9f3842a` | PASS | 成功 |

agent 與 SDD 的 8 次嘗試中，AI 共犯了 4 個錯：

- 1 個被 gate 擋下（`-Werror` 建置）。
- 3 個 gate 看不到：新的 helper 函式被放進 `#ifdef HAVE_USELOCALE` 裡，在沒有 `uselocale` 的平台上編譯失敗。
  **agent 和 SDD 兩種方法都犯了同一個錯**（#23、#26 的前兩次），是在 review #23 時人工發現的。

gate 的答案比對沒有放過任何行為差異（8 個版本的行為都和原版相同）；漏掉的全部是「在別的平台能不能編譯」。
這個缺口已由 CI 的 `portable` job（#57）補上：不帶 `uselocale` 再建置一次，#23 的版本會被擋下。#26、#31、#36 合併後的版本也檢查過：
gate PASS（含 `strategy.txt`）、沒有 `uselocale` 時可以建置、差異模糊測試 3 分鐘沒有差異。

Role B 之後又做了人工決策（#40）、人工撰寫（#42、#44、#46、#48）與 5 次盲測 agent，共 16 次誠實重構，以及 8 次刻意攻擊（#38）；完整數據在 `docs/role-b-results.md` 與 `attacks/README.md`。

## 8. 重現

```bash
python3 mutation/mutate.py --out .build/mut --sample 450 --seed 27
python3 mutation/run.py .build/mut --jobs 2 --slowdown 5     # 2 核心約 1 小時
python3 mutation/report.py .build/mut --md docs/mutation-report.md
```

註：450 個中有 32 個的結果，來自加入 `strategy.txt` 之前、以 20 倍時間限制跑的一次中斷的完整執行；它們都沒有存活，
而 `strategy.txt` 沒有獨立抓到任何 mutant（第 6 節），所以不影響任何狀態。
