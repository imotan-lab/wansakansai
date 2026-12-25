# -*- coding: utf-8 -*-
"""X投稿を、Xの検索で探して消す（2026-11-06作成・2026-12-26に今のXの画面に合わせて作り直し）。

使い方:
  python scripts/delete_x_post_search.py --match "文言" --date 2026-11-05            # 探すだけ
  python scripts/delete_x_post_search.py --match "文言" --date 2026-11-05 --delete   # 消す
  --match と --date の組は、並べて何組でも書ける（1回のブラウザで順に見る）
  日付は scripts/check_x_posted.py {スポットID} で分かる。

- 日付の前後1日の自分の投稿を全部読み、本文に「文言」がある物だけを対象にする。
  文言での検索は0件を返すことがあるので使わない。その期間の投稿が1件も読めなければ「不明」とし、無いとは言わない
- 消す前に投稿のページを開き直して本文を確かめ、消した後にも開き直して無くなったことを確かめる
- 終了コード: 0=全部済んだ（探すだけの時は全部読めた） / 1=不明か失敗がある / 2=使い方の誤り
"""
import argparse
import datetime
import re
import sys
import urllib.parse

sys.path.insert(0, "C:/Users/imao_/.claude")
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from x_poster import _open_context, _new_page  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

ACCOUNT = "wansakansai"
READ = """() => [...document.querySelectorAll('article')].map(a => {
  const l = [...a.querySelectorAll('a[href*="/status/"]')].map(e => e.getAttribute('href'));
  return [l[0] || '', a.innerText];
})"""


def log(*a):
    print(f"[{datetime.datetime.now():%Y/%m/%d %H:%M:%S}]", *a, flush=True)


def read_posts(page, day):
    """その日の前後1日の自分の投稿を {投稿番号: 本文} で返す。"""
    q = f"from:{ACCOUNT} since:{day - datetime.timedelta(days=1)} until:{day + datetime.timedelta(days=2)}"
    page.goto("https://x.com/search?q=" + urllib.parse.quote(q) + "&src=typed_query&f=live",
              wait_until="domcontentloaded", timeout=60000)
    try:
        page.locator("article").first.wait_for(timeout=20000)
    except Exception:
        return {}
    posts, still = {}, 0
    while still < 3:
        page.wait_for_timeout(1200)
        before = len(posts)
        for href, text in page.evaluate(READ):
            m = re.match(rf"/{ACCOUNT}/status/(\d+)", href)
            if m:
                posts[m.group(1)] = text
        still = still + 1 if len(posts) == before else 0
        page.mouse.move(600, 500)
        page.mouse.wheel(0, 900)
    return posts


def open_post(page, pid):
    """投稿のページを開き、その投稿の article を返す。無ければ None。"""
    page.goto(f"https://x.com/{ACCOUNT}/status/{pid}", wait_until="domcontentloaded", timeout=60000)
    art = page.locator("article").filter(has=page.locator(f'a[href*="/status/{pid}"]')).first
    try:
        art.wait_for(timeout=12000)
        return art
    except Exception:
        return None


def delete_post(page, pid, match):
    art = open_post(page, pid)
    if art is None or match not in art.inner_text():
        log("!! 開き直した投稿に文言が無いので消さない:", pid)
        return False
    art.locator('button[aria-haspopup="menu"][aria-label="もっと見る"]').first.click(timeout=10000)
    page.get_by_role("menuitem").filter(has_text="削除").first.click(timeout=10000)
    page.wait_for_timeout(1000)
    page.locator('[role="dialog"], [role="alertdialog"]').last.get_by_role("button", name="削除", exact=True).click(timeout=10000)
    page.wait_for_timeout(3000)
    if open_post(page, pid) is not None:
        log("!! 消した後も投稿が残っている:", pid)
        return False
    body = page.inner_text("body")
    if not re.search(r"削除され|存在しません|見つかりません", body):
        log("!! 消えたかを確かめられない（画面の文が想定と違う）:", pid, body[:120].replace("\n", " / "))
        return False
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--match", action="append", required=True)
    ap.add_argument("--date", action="append", required=True)
    ap.add_argument("--delete", action="store_true")
    a = ap.parse_args()
    if len(a.match) != len(a.date) or any(len(m.strip()) < 3 for m in a.match):
        print("!! --match（3文字以上）と --date は同じ数だけ書く")
        return 2
    days = [datetime.date.fromisoformat(d) for d in a.date]
    bad = 0
    with sync_playwright() as p:
        browser, ctx = _open_context(p, ACCOUNT, True)
        page = _new_page(ctx)
        try:
            for match, day in zip(a.match, days):
                posts = read_posts(page, day)
                if not posts:
                    log(f"不明: {day} {match} … その期間の投稿が1件も読めない（少し空けて流し直す）")
                    bad += 1
                    continue
                hits = {k: t for k, t in posts.items() if match in t}
                log(f"{day} {match} … 読めた投稿 {len(posts)}件 / 対象 {len(hits)}件")
                for pid, t in hits.items():
                    log("  ", pid, "|", t.replace("\n", " / ")[:150])
                    if a.delete:
                        try:
                            ok = delete_post(page, pid, match)
                        except Exception as e:
                            log("!! 削除に失敗:", pid, type(e).__name__, str(e)[:200])
                            ok = False
                        log("   削除して、無くなったことを確かめた" if ok else "   消せていない", pid)
                        bad += not ok
        finally:
            browser.close()
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
