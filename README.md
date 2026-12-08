# agent-gates

一套 **防漂移的多代理作業流程 ＋ 確定性工程閘道** 通用技能包（跨專案、不綁技術棧，適用於 Antigravity、Claude Code、Devin、Codex 等支援 `SKILL.md` 的代理環境）。

> **核心哲學**：不要靠超長 Prompt 或人工 Code Review 去叮嚀 AI 不要犯錯；把規則轉化成**外圈契約驗收（`focus-loop`）**＋**內圈類 Lint 確定性閘道（`gate-audit` / `ast-guard` / `property-mutation-test`）**，讓人把注意力只留在最高槓桿的判斷點：**定意圖、審不變量與驗收條件、判最終成品**。
>
> **靈感與設計分軸**：
> * **內圈確定性閘道（`gate-audit`、`ast-guard`、`property-mutation-test`）**：基於 **Lauren Tan（`@poteto`）** 在 AIE Code Summit 提出的「確定性工程防線（由上而下取代模糊的軟體工廠口號）」及其開源技能庫 **[`pstack`](https://github.com/cursor/plugins/tree/main/pstack)**（跨平台鏡像 [`backnotprop/pstack`](https://github.com/backnotprop/pstack)）濃縮提煉、補齊實戰工具鏈缺口而成，與 `pstack` 互補而不重複造輪子。
> * **外圈作業流程（`focus-loop`）**：往**另一個獨立維度**延伸——解決的是「**多代理委派治理、人類注意力保護，以及明確知道系統該往哪個面向調整**」：透過派工契約指紋、環境重跑驗收、人類介入日誌與缺口方向分流（區分該補「契約驗收條件 `contract`」還是該補「內圈確定性機制 `mechanism`」），搭配定期抽審防判斷力鈍化，讓每一輪優化都有數據指向，而不是盲目加規則。

---

## 內含 4 支技能

| 圈層 | 技能 | 職責 |
| :--- | :--- | :--- |
| **外圈：作業流程** | `skills/focus-loop/` | 多代理派工契約（`quick`／完整契約＋SHA-256 指紋）、環境重跑驗收（`verify`/`accept`）、人類介入與缺口日誌、每週抽審（防自動化反諷與古德哈特腐化）。 |
| **內圈：L0→L6 總健檢** | `skills/gate-audit/` | 由上而下盤點 L0（`specframe` 規格與不變量）→ L6（快速回饋迴圈與 CI），內建 **Anti-False-Green Coverage Meter**（防假綠燈）與棘輪分流。 |
| **內圈：L1→L2 AST** | `skills/ast-guard/` | 用 `ast-grep` 打造 0 誤報結構閘門（含 3 種紅隊繞過檢查、封閉形狀、雙向委派、真實碼複本驗證）與全倉確定性 Codemod，並支援 `INV-` 編號回聲。 |
| **內圈：L3→L4 測試** | `skills/property-mutation-test/` | CI 測試覆蓋稽核、丟棄用 worktree 突變抽查、零依賴 Seeded PBT（fail-closed／`TZ=UTC`）、並行 check-then-act 探針、真實碼無狀態交錯窮舉與 `[INV-…]` 編號回聲。 |

---

## 安裝與同步

### 本機一鍵安裝（Windows PowerShell）

```powershell
.\install.ps1
```

預設用 junction（目錄連結，不需要系統管理員權限）把 `skills/*` 掛到下面兩個地方，之後 `git pull` 一次，所有代理就都用到新版：
* `~/.agents/skills/`（Antigravity、Devin、Codex 等標準探索路徑）
* `~/.claude/skills/`（Claude Code）

```powershell
.\install.ps1 -Copy                               # 改成複製檔案（環境不能跟隨連結時）
.\install.ps1 -Targets "$HOME\.claude\skills"     # 只裝到指定位置（多個用逗號；用 powershell -File 呼叫時改用分號 "a;b"）
```

`focus-loop` 的 CLI 需要 Python 3.7+，只用標準函式庫，不用另外安裝套件。

### 與上游生態搭配
* **第一段規格閘道**：搭配 `specframe`（`invariants.md`、`check --code --fail-on-unverifiable`、`contract`）自動完成 `INV-` 編號回聲與棘輪回流。
* **中下游工程紀律**：搭配 `pstack`（`npx skills add backnotprop/pstack`）的 `/architect`、`/create-verification-skill`、`/create-formal-verification-skill`、`/statechart`、`/interrogate`。
