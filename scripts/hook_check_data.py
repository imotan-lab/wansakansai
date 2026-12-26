"""データを直したら自動で点検するフック（Claude Code の PostToolUse・2026-12-12導入）。

Edit / Write で data/spots.json か data/dangers.json を書き換えた直後に、
同じリポジトリの点検スクリプトを流す。
  spots.json   → scripts/check_spot_data.py --json / scripts/check_writing_style.py --json（直さない）
  dangers.json → scripts/check_dangers.py --quiet

★知らせるだけで止めない★ 自動タスク（スポット更新 am/pm・危険情報）の中でも動くので、
NGがあっても終了コードは0。NGの中身は additionalContext で Claude に渡す。
フック自身が壊れた時も作業は止めない（ログに残し、Claude に「点検できなかった」と伝える）。
正常な時は何も出さない（ログに1行残すだけ）。

点検するリポジトリは「書き換えたファイルの2つ上のフォルダ」。写しで試験する時は、
写しの中の data/spots.json を指す入力を渡せば、写しの scripts が流れる。

ログ: C:/Users/imao_/.claude/logs/wsk_datahook_YYYY-MM-DD.log（各行に [yyyy/MM/dd HH:MM:SS]）

試験: python scripts/test_hook_check_data.py
"""
import json
import os
import subprocess
import sys
from datetime import datetime
from pathlib import Path

LOG_DIR = Path("C:/Users/imao_/.claude/logs")
TIMEOUT = 120
TARGETS = {"spots.json", "dangers.json", "seasonal_notes.json"}


def log(lines):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now()
    path = LOG_DIR / f"wsk_datahook_{now:%Y-%m-%d}.log"
    stamp = now.strftime("%Y/%m/%d %H:%M:%S")
    with open(path, "a", encoding="utf-8") as f:
        for ln in lines:
            for part in str(ln).splitlines() or [""]:
                f.write(f"[{stamp}] {part}\n")


def run(root: Path, args):
    # 点検スクリプトの出力を UTF-8 にそろえる（Windows の既定は cp932 で、読むと化ける）
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
    p = subprocess.run(
        [sys.executable, *args], cwd=root, capture_output=True,
        timeout=TIMEOUT, encoding="utf-8", errors="replace", env=env,
    )
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def check_spots(root: Path):
    """NGの文のリストを返す"""
    ngs = []
    code, out = run(root, ["scripts/check_spot_data.py", "--json"])
    try:
        ngs += [f"check_spot_data: {n}" for n in json.loads(out.strip().splitlines()[-1])["ngs"]]
    except Exception:
        if code != 0:
            ngs.append(f"check_spot_data が読めない結果を返した（終了コード{code}）: {out.strip()[:300]}")
    code, out = run(root, ["scripts/check_writing_style.py", "--json"])
    try:
        d = json.loads(out)
        for it in d["auto_fixed"]:
            ngs.append(f"check_writing_style: {it['name']} の備考に機械で直せる表記の誤りがある（--fix で直る）")
        for it in d["manual_required"]:
            ngs.append(f"check_writing_style: {it['name']}: {', '.join(it['issues'])}")
    except Exception:
        if code != 0:
            ngs.append(f"check_writing_style が読めない結果を返した（終了コード{code}）: {out.strip()[:300]}")
    return ngs


def check_dangers(root: Path):
    code, out = run(root, ["scripts/check_dangers.py", "--quiet"])
    if code == 0:
        return []
    lines = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return [f"check_dangers: {ln}" for ln in lines] or [f"check_dangers が終了コード{code}で終わった"]


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8", errors="replace") or "{}")
    except Exception as ex:
        log([f"[hook] 入力を読めない: {ex}（点検せず終わる）"])
        return 0
    tool = data.get("tool_name", "")
    fp = (data.get("tool_input") or {}).get("file_path") or ""
    p = Path(fp)
    if p.name not in TARGETS or p.parent.name != "data":
        return 0  # 対象外のファイルは記録もしない（Edit のたびにログが増えるため）
    root = p.parent.parent
    if not (root / "scripts" / "check_spot_data.py").is_file():
        return 0  # わんさかんさいの data フォルダではない
    log([f"[hook] 開始 tool={tool} file={fp}"])
    try:
        ngs = check_spots(root) if p.name == "spots.json" else check_dangers(root)
    except Exception as ex:
        msg = f"[hook] 点検スクリプトを流せなかった: {type(ex).__name__}: {ex}"
        log([msg])
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PostToolUse",
            "additionalContext": f"{p.name} を書き換えた後の自動点検が動かなかった（{type(ex).__name__}）。手で点検スクリプトを流すこと。",
        }}, ensure_ascii=False))
        return 0
    if not ngs:
        log([f"[hook] 結果 OK（{p.name}・NG 0件）"])
        return 0
    log([f"[hook] 結果 NG {len(ngs)}件（{p.name}）"] + [f"  NG: {n}" for n in ngs])
    shown = ngs[:30]
    more = f"\n…ほか{len(ngs) - 30}件" if len(ngs) > 30 else ""
    print(json.dumps({"hookSpecificOutput": {
        "hookEventName": "PostToolUse",
        "additionalContext": (
            f"【自動点検】{p.name} を書き換えた直後の点検で NG が {len(ngs)} 件出た（作業は止めていない）。"
            "公開・コミットの前に直すか、意図した変更なら理由を確かめること。\n"
            + "\n".join(shown) + more
        ),
    }}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as ex:  # フックが落ちても作業は止めない
        try:
            log([f"[hook] 想定外のエラー: {type(ex).__name__}: {ex}"])
        except Exception:
            pass
        sys.exit(0)
