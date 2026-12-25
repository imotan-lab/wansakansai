#!/usr/bin/env python3
"""
危険情報のX自動投稿スクリプト

data/dangers.json と scripts/dangers_prev.json を比較し、
追加・更新されたエントリのみXに投稿する。削除は投稿しない。

投稿結果は scripts/x_post_result.json に保存。
タスクはそれをメール通知に渡す。

使い方:
  python post_danger_to_x.py                # 実投稿
  python post_danger_to_x.py --dry-run      # 投稿せず文面だけ出力
"""

import json
import random
import re
import sys
import time
from pathlib import Path

# x_poster.py, refresh_x_cookies.py を import パスに追加
sys.path.insert(0, "C:/Users/imao_/.claude")
from x_poster import post_tweet, count_x_weight, MAX_TWEET_WEIGHT  # noqa: E402
from refresh_x_cookies import refresh_with_auto_chrome  # noqa: E402
from clear_x_cache import clear_account, human_size  # noqa: E402

# 投稿履歴（x_post_history.json）への記録に使う。
# ★2026-08-31追加★ 以前は危険情報の投稿だけ履歴に残らず、
# scripts/check_x_posted.py で「投稿したか」を調べても検出できなかった。
sys.path.insert(0, str(Path(__file__).resolve().parent))
from x_auto_helpers import load_history, save_history, record_post  # noqa: E402

PROJECT_DIR = Path(__file__).resolve().parent.parent
DANGERS_PATH = PROJECT_DIR / "data" / "dangers.json"
PREV_PATH = PROJECT_DIR / "scripts" / "dangers_prev.json"
RESULT_PATH = PROJECT_DIR / "scripts" / "x_post_result.json"

ACCOUNT = "wansakansai"
SITE_URL = "https://wansakansai.com/danger.html"

# locationキーワード → 都道府県 のマッピング
PREF_KEYWORDS = {
    "大阪": ["大阪", "堺", "羽曳野", "大東", "河内長野", "平野区", "西淀川", "東住吉",
            "城東", "東大阪", "豊中", "吹田", "高槻", "池田", "茨木", "枚方", "岸和田",
            "八尾", "泉大津", "松原", "柏原", "和泉", "藤井寺", "東淀川", "此花",
            "港区", "大正", "天王寺", "浪速", "西成", "旭区", "都島", "福島", "北区",
            "西区", "中央区", "住之江", "住吉"],
    "兵庫": ["神戸", "姫路", "尼崎", "明石", "西宮", "芦屋", "伊丹", "加古川", "宝塚",
            "三木", "川西", "高砂", "丹波", "小野", "加西", "養父", "朝来", "淡路"],
    "京都": ["京都", "宇治", "舞鶴", "福知山", "綾部", "亀岡", "城陽", "向日", "長岡京",
            "八幡", "京田辺", "京丹後", "南丹", "木津川"],
    "奈良": ["奈良", "大和", "生駒", "橿原", "桜井", "五條", "御所", "天理", "宇陀"],
    "滋賀": ["大津", "彦根", "長浜", "近江", "草津", "守山", "栗東", "甲賀", "野洲",
            "湖南", "高島", "東近江", "米原"],
    "和歌山": ["和歌山", "海南", "橋本", "有田", "御坊", "田辺", "新宮", "紀の川",
              "岩出", "白浜", "串本"],
}


def detect_prefecture(location: str) -> str | None:
    # 府県名がそのまま書いてあればそれを先に使う（2026-11-25。「近江八幡市」が京都の「八幡」に当たっていた）
    full = {"大阪府": "大阪", "兵庫県": "兵庫", "京都府": "京都", "奈良県": "奈良", "滋賀県": "滋賀", "和歌山県": "和歌山"}
    hits = sorted((location.find(k), v) for k, v in full.items() if k in location)
    if len(hits) >= 2:
        # 複数の府県にまたがる項目は、先頭の府県のタグにしない（関西のタグにする）
        return None
    if hits:
        return hits[0][1]
    for pref, keywords in PREF_KEYWORDS.items():
        for k in keywords:
            if k in location:
                return pref
    return None


def build_hashtags(entry: dict) -> str:
    tags = ["#わんさかんさい", "#犬のいる暮らし"]
    pref = detect_prefecture(entry.get("location", ""))
    tags.append(f"#{pref}わんこ" if pref else "#関西わんこ")
    tags.append("#犬の安全")
    if "毒餌" in entry.get("type", ""):
        tags.append("#毒餌注意")
    return " ".join(tags)


def load_json(path: Path, default):
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def diff_entries(current: list, prev: list):
    """(added, updated) を返す。削除は無視。"""
    prev_by_id = {e["id"]: e for e in prev}
    added, updated = [], []
    for e in current:
        p = prev_by_id.get(e["id"])
        if p is None:
            added.append(e)
        elif p.get("description") != e.get("description") or p.get("location") != e.get("location") or p.get("type") != e.get("type"):
            updated.append(e)
    return added, updated


def last_posted_text(history: dict, danger_id: str):
    """その危険情報について、最後に投稿できた文面を返す（無ければ None）。"""
    for p in reversed(history.get("posts", [])):
        if p.get("spot_id") == danger_id and p.get("post_type") == "danger":
            return p.get("text_full") or None
    return None


def split_same_text(targets, history=None):
    """前回と同じ文面になる更新を分ける。(投稿するもの, 見送るもの) を返す。

    毎日追記される項目（クマの出没など）は、中身が変わっても投稿の文面が同じになり、
    同じ投稿が何日も続いていた（2026-12-25・運営者決定「同じ文面なら出さない」）。
    見送るのは「更新」だけ。「追加」は必ず投稿する。
    履歴が読めない時は見送らずに全部投稿する（黙って出なくなる方を避ける）。
    """
    if history is None:
        try:
            history = load_history()
        except Exception as e:
            print(f"History: 読めないため、同じ文面の見送りはしない ({type(e).__name__}: {e})")
            return list(targets), []
    kept, same = [], []
    for entry, change_type in targets:
        text = build_post_text(entry, change_type)
        last = last_posted_text(history, entry["id"])
        if change_type == "更新" and last is not None and last.strip() == text.strip():
            same.append({
                "id": entry["id"],
                "change_type": change_type,
                "location": entry.get("location", ""),
                "text": text,
            })
        else:
            kept.append((entry, change_type))
    return kept, same


def shorten_location(location: str):
    """場所の表記を、長い順に短い順へ並べた候補として返す。

    ★1文字ずつ削ってはいけない★
    以前は文字数に収まるまで末尾を1文字ずつ削っていたため、括弧の途中で切れて
    閉じ括弧のない意味の通らない投稿が公開された（2026-09-03・danger-017）。
    区切りのいい位置でだけ短くし、括弧を開いたまま終わらせない。

    候補の順番:
      1. そのまま
      2. 括弧の中身を落とす（「関西全域（〜〜）」→「関西全域」）
      3. 括弧の外を「、」「・」で区切って前から詰める（末尾に「ほか」）
      4. 最初の区切りだけ（最後の砦）
    """
    loc = (location or "").strip()
    if not loc:
        return [""]

    cands = [loc]

    # 2. 括弧（全角・半角）の中身だけを落とす
    #    以前は最初の括弧より後ろを全部捨てていたため、複数の府県にまたがる項目が
    #    先頭の「大阪府北部」だけになり、中身が変わっても同じ文面が続いた（2026-12-25）。
    head = loc
    while True:
        cut = re.sub(r"[（(][^（()）]*[）)]", "", head)
        if cut == head:
            break
        head = cut
    # 閉じていない括弧が残ったら、そこから後ろは捨てる（括弧を開いたまま終わらせない）
    head = re.split(r"[（(]", head, maxsplit=1)[0]
    head = re.sub(r"[、・]{2,}", "、", head).strip("、・ 　")
    if head and head != loc:
        cands.append(head)
    base = head or loc

    # 3. 区切りで前から詰める
    parts = [p for p in re.split(r"[、・]", base) if p.strip()]
    for n in range(len(parts) - 1, 0, -1):
        s = "、".join(parts[:n])
        if n < len(parts):
            s += "ほか"
        if s not in cands:
            cands.append(s)

    # 4. 最後の砦
    if parts and parts[0] not in cands:
        cands.append(parts[0])
    return cands


def build_post_text(entry: dict, change_type: str) -> str:
    """危険情報エントリから投稿本文を生成（入口として最低限の情報）。"""
    location = entry.get("location", "")
    type_ = entry.get("type", "")
    hashtags = build_hashtags(entry)

    def build(loc: str) -> str:
        return (
            f"【危険情報{change_type}】\n"
            f"{loc}\n"
            f"種別: {type_}\n\n"
            f"詳しくはサイトをご覧ください\n"
            f"{SITE_URL}\n\n"
            f"{hashtags}"
        )

    for candidate in shorten_location(location):
        if count_x_weight(build(candidate)) <= MAX_TWEET_WEIGHT:
            return build(candidate)
    # ここには来ない想定（shorten_location の最後は必ず短い）が、来たら空で返す
    return build("")


def main():
    dry_run = "--dry-run" in sys.argv

    current = load_json(DANGERS_PATH, [])
    prev = load_json(PREV_PATH, None)

    # 初回実行: prev がなければ現在値をコピーして終了（全件を新規扱いしない）
    if prev is None:
        save_json(PREV_PATH, current)
        save_json(RESULT_PATH, {"initialized": True, "posts": []})
        print("初回実行: dangers_prev.json を初期化しました（投稿なし）")
        return 0

    added, updated = diff_entries(current, prev)

    targets = [(e, "追加") for e in added] + [(e, "更新") for e in updated]

    # 前回と同じ文面になる更新は投稿しない（2026-12-25・運営者決定）
    targets, same_text = split_same_text(targets)
    for st in same_text:
        print(f"[{st['change_type']}] {st['id']}: 前回と同じ文面のため投稿しない")

    if not targets:
        save_json(RESULT_PATH, {"posts": [], "skipped_same_text": same_text})
        print("投稿対象なし" + (f"（前回と同じ文面のため見送り {len(same_text)}件）" if same_text else ""))
        # prev を最新で上書き（削除や順序変更だけだった場合も追従）。
        # 試し実行で見送りがあった時は上書きしない（本番の実行に判断を残す）
        if not (dry_run and same_text):
            save_json(PREV_PATH, current)
        return 0

    # 投稿時刻のランダム化（bot検出対策）
    # タスク実行時刻は固定だが、実投稿を0〜30分の範囲でずらす
    if not dry_run:
        jitter_sec = random.randint(0, 1800)
        print(f"Posting jitter: {jitter_sec}秒待機（{jitter_sec // 60}分{jitter_sec % 60}秒）")
        time.sleep(jitter_sec)

    # 投稿前にCookieをリフレッシュ（専用Chromeを一時起動→取得→終了、失敗しても続行）
    if not dry_run:
        ok, msg = refresh_with_auto_chrome(ACCOUNT)
        print(f"Cookie refresh: {'OK' if ok else 'SKIP'} - {msg}")

    posts = []
    for i, (entry, change_type) in enumerate(targets):
        # 2件目以降は投稿間に30〜120秒のランダム待機（連投パターン回避）
        if i > 0 and not dry_run:
            gap = random.randint(30, 120)
            print(f"Inter-post jitter: {gap}秒待機")
            time.sleep(gap)

        text = build_post_text(entry, change_type)
        if dry_run:
            posts.append({
                "id": entry["id"],
                "change_type": change_type,
                "location": entry.get("location", ""),
                "text": text,
                "success": None,
                "message": "dry-run",
            })
            print(f"--- [{change_type}] {entry['id']} ---")
            print(text)
            print()
            continue

        ok, msg = post_tweet(ACCOUNT, text)
        posts.append({
            "id": entry["id"],
            "change_type": change_type,
            "location": entry.get("location", ""),
            "text": text,
            "success": ok,
            "message": msg,
        })
        print(f"[{change_type}] {entry['id']}: {'OK' if ok else 'NG'} - {msg}")

    save_json(RESULT_PATH, {"posts": posts, "skipped_same_text": same_text})

    # 実投稿モードなら prev を更新（次回以降の差分基準にする）
    if not dry_run:
        save_json(PREV_PATH, current)

        # 投稿履歴に記録する（スポット削除前の確認 scripts/check_x_posted.py が参照する）。
        # spot_id には危険情報のID（danger-0XX）を入れる。
        try:
            history = load_history()
            recorded = 0
            for p in posts:
                if p.get("success"):
                    record_post(history, p["id"], "danger", p.get("text", ""))
                    # record_post は text_preview を60字で切るが、危険情報は location が
                    # 長く語句が末尾に来ることがあるため、検索漏れ防止に全文を保持する
                    history["posts"][-1]["text_full"] = p.get("text", "")
                    recorded += 1
            if recorded:
                save_history(history)
                print(f"History: {recorded}件を x_post_history.json に記録")
        except Exception as e:
            # 履歴記録の失敗で投稿処理を落とさない（投稿自体は成功しているため）
            print(f"History: ERR ({type(e).__name__}: {e})")

        # 投稿でChromeを起動してキャッシュが増えたのでクリア（ログイン情報は残る）
        # Chromeが動いているケース（想定外）は clear_account 側でスキップされる
        try:
            r = clear_account(ACCOUNT)
            if r["skipped"]:
                print(f"Cache clear: SKIP ({r['reason']})")
            else:
                print(f"Cache clear: OK ({human_size(r['freed_bytes'])} 解放)")
        except Exception as e:
            print(f"Cache clear: ERR ({type(e).__name__}: {e})")

    return 0


if __name__ == "__main__":
    sys.exit(main())
