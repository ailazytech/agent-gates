---
# 契約:工作進入系統的唯一入口。沒有通過 `focus-loop check` 的契約不准派工。
# id 建議:日期-短描述,全專案唯一。
id: YYYY-MM-DD-short-slug
# risk:low=可逆/內部/小範圍 medium=一般功能 high=部署/刪除/對外/金流
risk: medium
# cwd:驗收指令在哪個目錄下跑(預設:契約檔所在目錄)
cwd: .
# timeout:每條驗收指令的秒數上限
timeout: 120
# shell:驗收指令用哪個 shell 跑。bash/sh/cmd/powershell/pwsh,或 POSIX shell 執行檔的絕對路徑。
# 不寫 = 系統預設(Windows 是 cmd.exe,其他是 /bin/sh)。Windows 上的 bash 會用 Git for Windows 內附的,不會叫到 WSL。
shell: bash
---

# 目標
為什麼做、做到什麼。寫給一個零上下文的人看:他讀完這段就知道成品長什麼樣。
（寫一兩句意圖,不要寫實作細節——細節是執行者的設計空間。）

# 非目標
這次明確不做什麼。防止範圍蔓延,也防止執行者「順手」改東西。
（至少一條;想不出來通常代表目標邊界還沒想清楚。）

# 驗收指令
每條一行,格式 `- \`指令\``,在 cwd 下跑,exit 0 算過。
好條件的標準（check 驗不出來,靠你審）:
- 從使用者的角度驗,不從實作的角度驗:「curl 回 200 且內容含 X」好過「測試有跑」
- 每條失敗時能明確指出什麼壞了;「測試要過」「功能正常」是廢話,不是條件
- 涵蓋這次改動的關鍵行為,不多不少
- 指令語法要跟 frontmatter 的 `shell` 一致(`VAR=x cmd`、`<<<`、`[ ]` 是 bash 語法,cmd.exe 跑會直接失敗)

- `echo replace-me-with-real-check`

# 證據要求
機械化驗收不到的部分,轉成 artifact:截圖檔路徑、錄屏、指定操作路徑的走查結果。
報告沒附這些證據,視同未做。
（例:evidence/login-after-fix.png,操作路徑:開 /login→輸入錯密碼→看到錯誤訊息）

# 約束
不准動的範圍、權限限制、要先問才能做的事。
（沒有就寫「無」,不要留空——寫「無」代表想過了。）
