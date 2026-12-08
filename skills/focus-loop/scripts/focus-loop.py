#!/usr/bin/env python3
"""focus-loop — 防漂移流程的最小機制層。

職責只有三個:把「沒有可執行驗收條件的工作」擋在門外(check)、
讓驗收變成環境的重跑而不是誰的宣告(verify)、把人類介入與驗收缺口
記成可計數的資料(log / report / audit)。狀態記錄是操作的副產品:
check --dispatch、verify、accept 都會自動記事件,不靠紀律手動補。

store 解析順序:--store > FOCUS_LOOP_HOME > 從錨點往上找 .focus-loop/
(契約類指令的錨點是契約檔目錄,其餘是 cwd) > ~/.focus-loop。
驗收指令用契約 frontmatter 的 `shell` 跑(bash/sh/cmd/powershell/pwsh 或絕對路徑);
不寫就用系統預設 shell(Windows 是 cmd.exe,其他是 /bin/sh)。
契約格式見 templates/contract.md。純 stdlib,無第三方依賴,Python 3.7+。
"""
import argparse
import hashlib
import json
import os
import random
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

RISK_LEVELS = ("low", "medium", "high")
REQUIRED_FRONTMATTER = ("id", "risk")
# low 風險只需要核心區段;非目標與證據要求降為建議,降低小任務的進場成本
CORE_SECTIONS = ("目標", "驗收指令")
FULL_SECTIONS = ("目標", "非目標", "驗收指令", "證據要求")
CMD_RE = re.compile(r"^[-*]\s+`(.+?)`\s*$")
PLACEHOLDER_IDS = {"YYYY-MM-DD-short-slug"}
PLACEHOLDER_CMD_MARKERS = ("replace-me-with-real-check",)
STORE_DIRNAME = ".focus-loop"
SHELL_NAMES = ("bash", "sh", "cmd", "powershell", "pwsh")
# Windows 上這些目錄裡的 bash.exe 是 WSL 啟動器,指令會跑進另一個作業系統,不能拿來驗收
WSL_LAUNCHER_DIRS = ("system32", "sysnative", "windowsapps")


class ShellError(Exception):
    """unknown=True 代表契約寫錯(不認得的 shell);False 代表只是這台機器沒有。"""

    def __init__(self, msg, unknown=False):
        super().__init__(msg)
        self.unknown = unknown


def find_git_for_windows_shell(name):
    """Windows:從 git.exe 的位置推回 Git for Windows 內附的 bin/bash.exe 或 bin/sh.exe。
    bin/ 底下的是包裝程式,會先把 /usr/bin、/mingw64/bin 加進 PATH,grep、sed 等指令才找得到。"""
    git = shutil.which("git")
    if not git:
        return None
    git_dir = Path(git).resolve().parent  # .../Git/cmd 或 .../Git/mingw64/bin
    for root in (git_dir.parent, git_dir.parent.parent):
        candidate = root / "bin" / f"{name}.exe"
        if candidate.is_file():
            return str(candidate)
    return None


def resolve_shell(spec):
    """把契約的 shell 欄位解析成 (argv 前綴, 顯示名稱)。argv 前綴是 None 代表用系統預設 shell。"""
    if not spec:
        return None, "系統預設(Windows 是 cmd.exe,其他是 /bin/sh)"
    name = spec.strip()
    low = name.lower()
    if low == "cmd":
        if os.name != "nt":
            raise ShellError("shell: cmd 只能在 Windows 上用")
        return None, "cmd.exe"
    if low in ("bash", "sh"):
        exe = None
        if os.name == "nt":
            exe = find_git_for_windows_shell(low)
            if not exe:
                found = shutil.which(low)
                if found and Path(found).parent.name.lower() not in WSL_LAUNCHER_DIRS:
                    exe = found
        else:
            exe = shutil.which(low)
        if not exe:
            hint = "(Windows 需要 Git for Windows;System32 的 WSL bash 不算)" if os.name == "nt" else ""
            raise ShellError(f"這台機器找不到 {low}{hint}")
        return [exe, "-c"], exe
    if low in ("powershell", "pwsh"):
        exe = shutil.which(low)
        if not exe:
            raise ShellError(f"這台機器找不到 {low}")
        return [exe, "-NoProfile", "-NonInteractive", "-Command"], exe
    path = Path(name).expanduser()
    if path.is_absolute():
        if not path.is_file():
            raise ShellError(f"找不到 shell 執行檔 {path}")
        return [str(path), "-c"], str(path)
    raise ShellError(
        f"不認得的 shell `{name}`(可用 {'/'.join(SHELL_NAMES)},或 POSIX shell 執行檔的絕對路徑)",
        unknown=True,
    )


def file_sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def walk_up_store(anchor):
    """從 anchor 目錄往上找名為 .focus-loop 的目錄。"""
    d = Path(anchor).resolve()
    if d.is_file():
        d = d.parent
    for candidate in (d, *d.parents):
        s = candidate / STORE_DIRNAME
        if s.is_dir():
            return s
    return None


def resolve_store(args, anchor=None):
    raw = getattr(args, "store", None) or os.environ.get("FOCUS_LOOP_HOME")
    if raw:
        return Path(raw).expanduser()
    for a in (anchor, Path.cwd()):
        if a is None:
            continue
        found = walk_up_store(a)
        if found:
            return found
    return Path("~/.focus-loop").expanduser()


def log_file(store):
    return store / "log.jsonl"


def append_event(store, event):
    store.mkdir(parents=True, exist_ok=True)
    event = {"ts": now_iso(), "cwd": str(Path.cwd()), **event}
    with log_file(store).open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")
    return event


def read_events(store):
    path = log_file(store)
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line:
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return out


def parse_contract(path):
    """解析契約:扁平 frontmatter + markdown 區段 + 驗收指令清單。"""
    text = Path(path).read_text(encoding="utf-8")
    fm, body = {}, text
    if text.startswith("---"):
        end = text.find("\n---", 3)
        if end != -1:
            for line in text[3:end].strip().splitlines():
                if ":" in line and not line.strip().startswith("#"):
                    key, _, val = line.partition(":")
                    fm[key.strip()] = val.strip()
            body = text[end + 4:]

    sections = {}
    current, buf = None, []
    in_fence = False
    for line in body.splitlines():
        if re.match(r"^\s*```", line):
            in_fence = not in_fence
            if current is not None:
                buf.append(line)
            continue
        m = None if in_fence else re.match(r"^#\s+(.+?)\s*$", line)
        if m:
            if current is not None:
                sections[current] = "\n".join(buf).strip()
            current, buf = m.group(1), []
        elif current is not None:
            buf.append(line)
    if current is not None:
        sections[current] = "\n".join(buf).strip()

    commands = []
    raw = sections.get("驗收指令", "")
    for line in raw.splitlines():
        m = CMD_RE.match(line.strip())
        if m:
            commands.append(m.group(1))
    return {"frontmatter": fm, "sections": sections, "commands": commands, "path": str(path)}


def validate_contract(c):
    """回傳 (errors, warnings)。low 風險的簡化在這裡:非核心區段只警告。"""
    fm, sections = c["frontmatter"], c["sections"]
    errors, warnings = [], []

    for key in REQUIRED_FRONTMATTER:
        if not fm.get(key):
            errors.append(f"frontmatter 缺少 `{key}`")
    if fm.get("id") in PLACEHOLDER_IDS:
        errors.append(f"frontmatter 的 `id` 還是模板佔位符 `{fm['id']}`,請替換成真實 id")
    if fm.get("risk") and fm["risk"] not in RISK_LEVELS:
        errors.append(f"risk 必須是 {'/'.join(RISK_LEVELS)},現在是 `{fm['risk']}`")

    is_low = fm.get("risk") == "low"
    required = CORE_SECTIONS if is_low else FULL_SECTIONS
    for sec in required:
        if sec not in sections:
            errors.append(f"缺少 `# {sec}` 區段")
        elif sec != "驗收指令" and not sections[sec].strip():
            errors.append(f"`# {sec}` 是空的")
    if is_low:
        for sec in ("非目標", "證據要求"):
            if sec not in sections or not sections[sec].strip():
                warnings.append(f"low 風險可省略 `# {sec}`,但寫上通常更划算")
    if not c["commands"]:
        errors.append("`# 驗收指令` 沒有任何一條反引號指令(格式:- `指令`)")
    else:
        for cmd in c["commands"]:
            if any(marker in cmd for marker in PLACEHOLDER_CMD_MARKERS):
                errors.append(f"`# 驗收指令` 包含未替換的模板佔位指令:`{cmd}`")
    if fm.get("shell"):
        try:
            resolve_shell(fm["shell"])
        except ShellError as e:
            # 不認得的名字是契約錯;只是這台沒有,驗證可能在別台跑,所以只警告
            (errors if e.unknown else warnings).append(f"shell:{e}")
    else:
        warnings.append("沒寫 `shell`:驗收指令會用系統預設 shell(Windows 是 cmd.exe,其他是 /bin/sh);"
                        "用到 bash 語法或跨機器驗收時寫 `shell: bash`")
    return errors, warnings


def cmd_check(args):
    try:
        c = parse_contract(args.contract)
    except FileNotFoundError:
        print(f"FAIL 找不到契約檔:{args.contract}")
        return 1
    fm = c["frontmatter"]
    errors, warnings = validate_contract(c)

    if errors:
        print(f"FAIL 契約不合格,{len(errors)} 個問題:")
        for e in errors:
            print(f"  - {e}")
        print("\n沒有可執行驗收條件的工作不准進入系統。模板見 templates/contract.md")
        return 1
    print(f"PASS 契約 `{fm['id']}` 結構合格(risk={fm['risk']}, {len(c['commands'])} 條驗收指令)")
    for w in warnings:
        print(f"  建議:{w}")
    if getattr(args, "dispatch", False):
        sha = file_sha256(args.contract)
        store = resolve_store(args, anchor=args.contract)
        append_event(store, {
            "type": "dispatched",
            "item": fm["id"],
            "contract": str(Path(args.contract).resolve()),
            "sha256": sha,
        })
        print(f"已自動記錄 dispatched 事件(sha256={sha[:12]}, store: {store})")
    print("提醒:check 只驗結構。條件寫得好不好是判斷,照 SKILL.md 的『契約品質』自審。")
    return 0


QUICK_TEMPLATE = """---
id: {item_id}
risk: {risk}
cwd: {cwd}
timeout: {timeout}
{shell_line}---

# 目標
{goal}

# 驗收指令
{cmd_lines}
"""


def cmd_quick(args):
    """極簡模式:一個指令生出 low 風險契約。委派的小型工作用這個進場。"""
    item_id = args.id or "quick-" + datetime.now().strftime("%Y%m%d-%H%M%S") + f"-{random.randint(100, 999)}"
    cmd_lines = "\n".join(f"- `{cmd}`" for cmd in args.cmd)
    content = QUICK_TEMPLATE.format(
        item_id=item_id, risk=args.risk, cwd=args.cwd,
        timeout=args.timeout, goal=args.goal, cmd_lines=cmd_lines,
        shell_line=f"shell: {args.shell}\n" if args.shell else "",
    )
    store = resolve_store(args)
    cdir = store / "contracts"
    cdir.mkdir(parents=True, exist_ok=True)
    path = cdir / f"{item_id}.md"
    path.write_text(content, encoding="utf-8")
    print(f"已生成契約:{path}")
    # 直接驗一次並記下派工指紋,讓 quick 本身就是完整的進場門
    args.contract = str(path)
    args.dispatch = True
    return cmd_check(args)


def contract_cwd(fm, contract_path):
    raw_cwd = fm.get("cwd")
    if raw_cwd:
        p = Path(raw_cwd).expanduser()
        return p if p.is_absolute() else (contract_path.parent / p).resolve()
    return contract_path.parent


def latest_events_by_item(events):
    """每個 item 各類事件的最新一筆:{(type, item): event}"""
    latest = {}
    for e in events:
        key = (e.get("type"), e.get("item"))
        if key[0] and key[1]:
            latest[key] = e
    return latest


def cmd_verify(args):
    try:
        c = parse_contract(args.contract)
    except FileNotFoundError:
        print(f"FAIL 找不到契約檔:{args.contract}")
        return 1
    if not c["commands"]:
        print("FAIL 契約沒有驗收指令,先跑 check 修正")
        return 1

    fm = c["frontmatter"]
    item = fm.get("id") or Path(args.contract).stem
    contract_path = Path(args.contract).resolve()
    cwd = contract_cwd(fm, contract_path)
    timeout = int(fm.get("timeout") or args.timeout)
    try:
        shell_prefix, shell_desc = resolve_shell(fm.get("shell"))
    except ShellError as e:
        print(f"FAIL {e}(沒有執行任何驗收指令)")
        return 1
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    store = resolve_store(args, anchor=args.contract)
    evdir = store / "evidence" / item / stamp
    evdir.mkdir(parents=True, exist_ok=True)

    current_sha = file_sha256(contract_path)
    dispatched_sha = None
    for e in read_events(store):
        if e.get("type") == "dispatched" and e.get("item") == item and e.get("sha256"):
            dispatched_sha = e["sha256"]
    contract_modified = dispatched_sha is not None and dispatched_sha != current_sha
    if contract_modified:
        print(f"[WARN] 契約 `{item}` 與派工時指紋不符(派工 {dispatched_sha[:12]} vs 現在 {current_sha[:12]}),請確認驗收條件未被執行者竄改!")

    print(f"shell: {shell_desc}")
    results = []
    for i, cmd in enumerate(c["commands"], 1):
        print(f"[{i}/{len(c['commands'])}] {cmd}")
        try:
            proc = subprocess.run(
                cmd if shell_prefix is None else shell_prefix + [cmd],
                shell=shell_prefix is None, cwd=cwd, timeout=timeout,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            )
            out, err, code = proc.stdout, proc.stderr, proc.returncode
        except subprocess.TimeoutExpired as e:
            out, err, code = e.stdout or b"", (e.stderr or b"") + b"\n[TIMEOUT]", 124
        except OSError as e:
            out, err, code = b"", f"[無法啟動 shell] {e}".encode("utf-8"), 127
        (evdir / f"cmd-{i}.out").write_bytes(out or b"")
        (evdir / f"cmd-{i}.err").write_bytes(err or b"")
        ok = code == 0
        results.append({"cmd": cmd, "exit": code, "pass": ok})
        print(f"  exit={code} {'PASS' if ok else 'FAIL'}")
        if not ok and not args.keep_going:
            print("  (第一條失敗即停止;要全部跑完加 --keep-going)")
            break

    passed = bool(results) and all(r["pass"] for r in results) and len(results) == len(c["commands"])
    verdict = {
        "item": item, "pass": passed, "risk": fm.get("risk"),
        "ts": now_iso(), "results": results,
        "contract": str(contract_path),
        "shell": shell_desc,
        "sha256": current_sha,
        "contract_modified": contract_modified,
    }
    (evdir / "verdict.json").write_text(json.dumps(verdict, ensure_ascii=False, indent=2), encoding="utf-8")
    append_event(store, {
        "type": "verified", "item": item, "pass": passed,
        "commands_run": len(results), "commands_total": len(c["commands"]),
        "evidence": str(evdir),
        "shell": shell_desc,
        "sha256": current_sha,
        "contract_modified": contract_modified,
    })
    print(f"\n{'PASS' if passed else 'FAIL'} 驗證「{item}」{'通過' if passed else '未通過'}。證據:{evdir}")
    print("注意:這只覆蓋驗收指令。證據要求裡的 artifact(截圖等)仍要人眼或下一層檢查。")
    print(f"下一步:看完證據後用 focus-loop.py accept {args.contract} 結案(或 --reject)。")
    return 0 if passed else 1


def cmd_accept(args):
    """結案捷徑:驗收判斷的一個指令。會先做異常預檢,但最終判斷永遠是人的。"""
    target = args.contract_or_id
    contract_path = Path(target)
    item, fm = None, {}
    if contract_path.exists():
        try:
            c = parse_contract(contract_path)
            fm = c["frontmatter"]
            item = fm.get("id")
        except Exception:
            pass
    if not item:
        item = target  # 不是檔案,直接當 item id

    store = resolve_store(args, anchor=str(contract_path) if contract_path.exists() else None)
    latest = latest_events_by_item(read_events(store))

    verified = latest.get(("verified", item))
    verdict = "reject" if args.reject else "accept"
    warnings = []
    if verified is None:
        warnings.append(f"`{item}` 沒有任何 verify 紀錄——你是在驗收一個環境沒重跑過的東西")
    else:
        if not verified.get("pass"):
            warnings.append(f"最近一次 verify 是 FAIL({'證據:' + verified.get('evidence', '?')})")
        if verified.get("contract_modified"):
            warnings.append("契約在派工後被改過(contract_modified),確認驗收條件沒被執行者動過")
    if args.reject and verified and verified.get("pass"):
        print("提示:verify 全過但你拒絕——這是契約缺陷訊號,記得補 log gap --direction contract。")

    for w in warnings:
        print(f"[WARN] {w}")
    event = {
        "type": "acceptance", "item": item, "verdict": verdict,
        "risk": fm.get("risk") or None,
    }
    if verified and verified.get("evidence"):
        event["evidence"] = verified["evidence"]
    if args.notes:
        event["notes"] = args.notes
    append_event(store, {k: v for k, v in event.items() if v is not None})
    print(f"已記錄驗收:{item} → {verdict}")
    return 0


def cmd_log(args):
    event = {"type": args.type}
    for key in ("item", "stage", "what", "mechanism", "direction", "missing", "verdict", "outcome", "notes"):
        val = getattr(args, key, None)
        if val:
            event[key] = val
    if args.type == "dispatched" and getattr(args, "contract", None):
        cp = Path(args.contract).resolve()
        if not cp.exists():
            print(f"FAIL 找不到契約檔:{args.contract}")
            return 1
        event["contract"] = str(cp)
        event["sha256"] = file_sha256(cp)
    anchor = args.contract if getattr(args, "contract", None) else None
    append_event(resolve_store(args, anchor=anchor), event)
    print(f"已記錄 {args.type} 事件")
    return 0


def cmd_init(args):
    target = Path.cwd() / STORE_DIRNAME
    if target.is_dir():
        print(f"已存在:{target}")
        return 0
    target.mkdir(parents=True)
    print(f"已建立專案 store:{target}")
    print("之後在這個目錄樹下的 focus-loop 操作都會自動用這個 store,跨專案指標不混算。")
    print("建議把 .focus-loop/ 加進 .gitignore(運營資料,不該進版本庫)。")
    return 0


def within(ts, since):
    try:
        return datetime.fromisoformat(ts) >= since
    except (ValueError, TypeError):
        return False


def cmd_report(args):
    store = resolve_store(args)
    since = datetime.now().astimezone() - timedelta(days=args.days)
    events = [e for e in read_events(store) if within(e.get("ts"), since)]

    verified = [e for e in events if e["type"] == "verified"]
    accepted = [e for e in events if e["type"] == "acceptance" and e.get("verdict") == "accept"]
    rejected = [e for e in events if e["type"] == "acceptance" and e.get("verdict") == "reject"]
    interventions = [e for e in events if e["type"] == "intervention"]
    gaps = [e for e in events if e["type"] == "gap"]
    audits = [e for e in events if e["type"] == "audit"]

    print(f"focus-loop 報告(近 {args.days} 天,store: {store})")
    print(f"  驗證次數 {len(verified)}|驗收通過 {len(accepted)}|驗收拒絕 {len(rejected)}")
    n = max(len(accepted), 1)
    print(f"  人類介入 {len(interventions)} 次 → 每件驗收 {len(interventions) / n:.2f} 次(北極星,應逐週下降)")
    contract_gaps = sum(1 for g in gaps if g.get("direction") == "contract")
    mechanism_gaps = sum(1 for g in gaps if g.get("direction") == "mechanism")
    print(f"  驗收缺口:契約缺陷 {contract_gaps}|機制缺陷 {mechanism_gaps}")
    bad_audits = [a for a in audits if a.get("outcome") not in (None, "pass")]
    print(f"  抽審 {len(audits)} 件,其中發現問題 {len(bad_audits)} 件")

    # 未閉合迴圈:漏記不靠紀律補救,靠攤在報表上
    latest = latest_events_by_item(events)
    dispatched_items = {item for (t, item) in latest if t == "dispatched"}
    verified_items = {item for (t, item) in latest if t == "verified"}
    closed_items = {item for (t, item) in latest if t == "acceptance"}
    unverified = sorted(dispatched_items - verified_items)
    unclosed = sorted(verified_items - closed_items)
    if unverified or unclosed:
        print("\n  未閉合迴圈(漏記或漏做,北極星會因此失真):")
        for item in unverified:
            print(f"    [派工未驗證] {item}")
        for item in unclosed:
            print(f"    [驗證未結案] {item} → 用 accept 補結案")

    if interventions:
        print("\n  介入明細(最近 5 筆):")
        for e in interventions[-5:]:
            print(f"    [{e['ts'][:10]}] {e.get('stage', '?')}: {e.get('what', '?')}")
    if len(interventions) < 3 and len(accepted) > 5 and not bad_audits:
        print("\n  警告:介入極少但驗收量大——確認是流程真的順,還是問題被藏起來(古德哈特)。抽審兜底。")
    return 0


def cmd_audit_pick(args):
    store = resolve_store(args)
    since = datetime.now().astimezone() - timedelta(days=args.days)
    events = read_events(store)
    accepted = [e for e in events
                if e["type"] == "acceptance" and e.get("verdict") == "accept"
                and within(e.get("ts"), since)]
    audited_items = {e.get("item") for e in events if e["type"] == "audit"}
    latest_accepted = {}
    for e in accepted:
        item = e.get("item")
        if item not in audited_items:
            latest_accepted[item] = e
    pool = list(latest_accepted.values())
    if not pool:
        print(f"近 {args.days} 天沒有可抽審的已驗收項目(全部抽過或尚無驗收)")
        return 0
    picks = random.sample(pool, min(args.n, len(pool)))
    verdicts = {}
    for e in events:
        if e["type"] == "verified" and e.get("pass"):
            verdicts[e.get("item")] = e
    print(f"抽審 {len(picks)} 件(重跑驗證、重看證據,結局用 log audit 記錄):")
    for p in picks:
        ev = verdicts.get(p.get("item"), {})
        print(f"  - {p.get('item')}(驗收於 {p['ts'][:10]})")
        if ev.get("evidence"):
            print(f"    證據:{ev['evidence']}")
    return 0


def main():
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = argparse.ArgumentParser(prog="focus-loop", description="防漂移流程的最小機制層")
    parser.add_argument("--store", help="store 目錄(預設:往上找 .focus-loop/,再退回 ~/.focus-loop;FOCUS_LOOP_HOME 可蓋)")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("init", help="在目前目錄建立專案 store(.focus-loop/)")
    p.set_defaults(fn=cmd_init)

    p = sub.add_parser("check", help="驗證契約結構(派工前的門)")
    p.add_argument("contract")
    p.add_argument("--dispatch", action="store_true", help="通過後自動記錄 dispatched 事件與契約指紋")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("quick", help="極簡進場:一個指令生成 low 風險契約並驗證")
    p.add_argument("goal", help="一句話目標")
    p.add_argument("--cmd", action="append", required=True, help="驗收指令,可重複")
    p.add_argument("--cwd", default=".", help="驗收指令的工作目錄(相對契約檔)")
    p.add_argument("--shell", help="驗收指令用的 shell:bash/sh/cmd/powershell/pwsh 或絕對路徑(預設:系統預設 shell)")
    p.add_argument("--risk", default="low", choices=RISK_LEVELS)
    p.add_argument("--timeout", default="120")
    p.add_argument("--id", help="自訂 item id(預設自動生成)")
    p.set_defaults(fn=cmd_quick)

    p = sub.add_parser("verify", help="重跑契約的驗收指令,產出證據")
    p.add_argument("contract")
    p.add_argument("--timeout", type=int, default=120, help="每條指令秒數上限")
    p.add_argument("--keep-going", action="store_true", help="失敗後繼續跑完所有指令")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("accept", help="結案:記錄驗收判斷,自動預檢異常並連結證據")
    p.add_argument("contract_or_id", help="契約檔路徑或 item id")
    p.add_argument("--reject", action="store_true", help="拒絕驗收")
    p.add_argument("--notes")
    p.set_defaults(fn=cmd_accept)

    p = sub.add_parser("log", help="手動記錄事件(intervention/gap/audit 等判斷時刻)")
    p.add_argument("type", choices=["intervention", "acceptance", "gap", "audit", "dispatched"])
    p.add_argument("--item")
    p.add_argument("--contract", help="dispatched:契約檔路徑(自動計算 sha256 指紋防竄改)")
    p.add_argument("--stage", help="intervention:在哪個階段(派工/實作/驗收/部署/文件/收尾)")
    p.add_argument("--what", help="intervention:人不得不做了什麼")
    p.add_argument("--mechanism", help="intervention:什麼機制本來可以抓到")
    p.add_argument("--direction", choices=["contract", "mechanism"], help="gap:缺口在契約還是機制")
    p.add_argument("--missing", help="gap:驗收條件或機制少了什麼")
    p.add_argument("--verdict", choices=["accept", "reject"], help="acceptance:驗收結果")
    p.add_argument("--outcome", choices=["pass", "fail"], help="audit:抽審結果")
    p.add_argument("--notes")
    p.set_defaults(fn=cmd_log)

    p = sub.add_parser("report", help="北極星指標、缺口統計、未閉合迴圈")
    p.add_argument("--days", type=int, default=14)
    p.set_defaults(fn=cmd_report)

    p = sub.add_parser("audit", help="抽審已驗收項目(防橡皮擦章與古德哈特)")
    p.add_argument("action", choices=["pick"])
    p.add_argument("--days", type=int, default=7)
    p.add_argument("--n", type=int, default=1)
    p.set_defaults(fn=cmd_audit_pick)

    args = parser.parse_args()
    sys.exit(args.fn(args))


if __name__ == "__main__":
    main()
