"""hook_check_data.py の試験（2026-12-12）。

本物の data/ は触らない。data/・scripts/・images/ を一時フォルダへ写し、
写しの spots.json・dangers.json をわざと壊して、フックが鳴ること・正常な時は静かなことを確かめる。
  python scripts/test_hook_check_data.py
全部通れば終了コード0。写しは最後にゴミ箱へ送る（send2trash）。
"""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HOOK = ROOT / "scripts" / "hook_check_data.py"


def call(payload):
    raw = payload if isinstance(payload, bytes) else json.dumps(payload, ensure_ascii=False).encode("utf-8")
    p = subprocess.run([sys.executable, str(HOOK)], input=raw, capture_output=True, timeout=300)
    return p.returncode, p.stdout.decode("utf-8", errors="replace").strip()


def edit(fp):
    return {"tool_name": "Edit", "tool_input": {"file_path": str(fp)}}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    work = Path(tempfile.mkdtemp(prefix="wsk_hooktest_"))
    fails = []

    def expect(name, cond, detail=""):
        print(("  OK  " if cond else "  NG  ") + name + ("" if cond else f"  {detail[:400]}"))
        if not cond:
            fails.append(name)

    try:
        for d in ("data", "scripts", "images"):
            shutil.copytree(ROOT / d, work / d, ignore=shutil.ignore_patterns("__pycache__"))
        spots = work / "data" / "spots.json"
        dangers = work / "data" / "dangers.json"
        s_orig = spots.read_text(encoding="utf-8")
        d_orig = dangers.read_text(encoding="utf-8")

        code, out = call(edit(spots))
        expect("正常な spots.json は静か", code == 0 and out == "", out)
        code, out = call(edit(dangers))
        expect("正常な dangers.json は静か", code == 0 and out == "", out)

        data = json.loads(s_orig)
        data[0]["lat"] = "abc"
        spots.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        code, out = call(edit(spots))
        expect("座標を壊すと鳴る（check_spot_data）", code == 0 and "check_spot_data" in out and "lat/lng" in out, out)

        data = json.loads(s_orig)
        data[1]["remarks"] = data[1]["remarks"] + "駐車場(無料)あり。"
        spots.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        code, out = call({"tool_name": "Write", "tool_input": {"file_path": str(spots)}})
        expect("半角括弧を入れると鳴る（check_writing_style）", code == 0 and "check_writing_style" in out, out)
        spots.write_text(s_orig, encoding="utf-8")

        dd = json.loads(d_orig)
        if dd:
            dd[0]["type"] = "気象"
        else:
            dd = [{"type": "気象"}]
        dangers.write_text(json.dumps(dd, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        code, out = call(edit(dangers))
        expect("種別を気象にすると鳴る（check_dangers）", code == 0 and "check_dangers" in out, out)
        dangers.write_text(d_orig, encoding="utf-8")

        spots.write_text("{ 壊れたJSON", encoding="utf-8")
        code, out = call(edit(spots))
        expect("JSONが壊れていても止めずに知らせる", code == 0 and out != "", out)
        spots.write_text(s_orig, encoding="utf-8")

        code, out = call(edit(work / "index.html"))
        expect("対象外のファイルは静か", code == 0 and out == "", out)
        code, out = call(b"not json")
        expect("入力が壊れていても終了コード0", code == 0 and out == "", out)
    finally:
        try:
            from send2trash import send2trash
            send2trash(str(work).replace("/", "\\"))
        except Exception as ex:
            print(f"  （写しをゴミ箱へ送れなかった: {ex}。場所: {work}）")

    print("=== 結果:", "全部OK" if not fails else f"NG {len(fails)}件 {fails}")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
