#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""ブログ記事の <img> に width / height（画像ファイルの実寸）と、2枚目からは loading="lazy" を書き込む（2026-09-25導入）。

loading="lazy" は 2026-12-26 に追加（記事を開いた瞬間に最大11MBを読んでいた）。1枚目は最初に見えるので付けない。

なぜ要るか:
  スポットのページから記事の節（#spot-{スポットID}）へ直接飛ぶようにしたところ、
  写真にサイズが書かれていないため、読み込む前は高さ0で並び、ブラウザは見出しへ飛んだあとで
  写真が読み込まれて見出しが大きく下へずれた（平草原公園の節で、飛んだ先が記事の先頭付近になった）。
  サイズを書いておけば、読み込む前から写真の場所が確保され、飛んだ位置がずれない。
  表示中にページがガタつくのも防げる。

2026-12-26 からは、公開日（article:published_time）と検索エンジン向けの記事の情報（BlogPosting）も書く。
公開日は、記事に無ければ流した日を入れる（公開した後は変えない）。題名と写真は記事に合わせて毎回書き直す。

css/style.css の img { max-width: 100%; height: auto; } があるので、書いた数値は縦横比として使われ、
表示の大きさは今までどおり（横幅いっぱいの写真が大きくなることはない）。

使い方:
  python scripts/add_blog_img_size.py          … blog/*.html（一覧と下書きを除く）を直す
  python scripts/add_blog_img_size.py --check  … 直さずに、サイズの無い <img> の数だけ出す（終了コード1＝残りあり）
ファイルの無い画像など、直せない物がある時はどちらでも終了コード1
すでに width がある <img> は触らない（何度流しても同じ結果になる）。
記事を足した時・写真を差し替えた時に流すこと。
"""
import argparse
import datetime
import html
import json
import re
import sys
from pathlib import Path

from PIL import Image

PROJECT = Path(__file__).resolve().parent.parent
BLOG = PROJECT / "blog"
IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
SRC_RE = re.compile(r'\ssrc="([^"]+)"', re.I)

PUB_RE = re.compile(r'<meta property="article:published_time" content="([^"]*)">')
LD_RE = re.compile(r'[ \t]*<script type="application/ld\+json" data-blog>.*?</script>\r?\n', re.S)


def add_article_data(text):
    """公開日のメタと BlogPosting を <head> に書く。必要な物が無ければ (元の文, 理由) を返す"""
    title = re.search(r'<h1 class="blog-title">(.*?)</h1>', text, re.S)
    url = re.search(r'<link rel="canonical" href="([^"]+)">', text)
    image = re.search(r'<meta property="og:image" content="([^"]+)">', text)
    desc = re.search(r'<meta name="description" content="([^"]*)">', text)
    if not (title and url and image and desc and "</head>" in text):
        return text, "題名・正規URL・og:image・説明文のどれかが無いので、記事の情報を書けない"
    nl = "\r\n" if "\r\n" in text else "\n"
    pub = PUB_RE.search(text)
    if pub:
        date = pub.group(1)
    else:
        date = datetime.date.today().isoformat()
        text = text.replace(image.group(0), image.group(0) + nl + f'  <meta property="article:published_time" content="{date}">', 1)
    site = {"@type": "Organization", "name": "わんさかんさい", "url": "https://wansakansai.com/"}
    data = {
        "@context": "https://schema.org",
        "@type": "BlogPosting",
        "headline": html.unescape(re.sub(r"<[^>]+>", "", title.group(1))).strip(),
        "description": html.unescape(desc.group(1)),
        "image": html.unescape(image.group(1)),
        "datePublished": date,
        "url": url.group(1),
        "mainEntityOfPage": url.group(1),
        "author": site,
        "publisher": site,
    }
    dumped = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    block = f'  <script type="application/ld+json" data-blog>{dumped}</script>{nl}'
    text = LD_RE.sub("", text)
    return text.replace("</head>", block + "</head>", 1), ""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    missing_total = 0
    problem_total = 0
    for f in sorted(BLOG.glob("*.html")):
        if f.stem == "index":
            continue
        with open(f, encoding="utf-8", newline="") as fp:
            text = fp.read()
        changed = 0
        problems = []
        seen = 0

        def fix(m):
            nonlocal changed, seen
            tag = m.group(0)
            seen += 1
            if seen > 1 and not re.search(r"\sloading=", tag, re.I):
                tag = tag[:-1].rstrip("/").rstrip() + ' loading="lazy">'
                changed += 1
            s = SRC_RE.search(tag)
            if re.search(r"\swidth=", tag, re.I):
                # 大きさが書いてあっても、画像そのものが無ければ知らせる
                if s and not s.group(1).startswith(("http:", "https:", "data:")) and not (f.parent / s.group(1)).resolve().is_file():
                    problems.append("ファイルが無い: " + s.group(1))
                return tag
            if not s or s.group(1).startswith(("http:", "https:", "data:")):
                problems.append("外部か src 無し: " + tag[:80])
                return tag
            path = (f.parent / s.group(1)).resolve()
            if not path.is_file():
                problems.append("ファイルが無い: " + s.group(1))
                return tag
            with Image.open(path) as im:
                w, h = im.size
            changed += 1
            return tag[:-1].rstrip("/").rstrip() + f' width="{w}" height="{h}">'

        new = IMG_RE.sub(fix, text)
        with_data, why = add_article_data(new)
        if why:
            problems.append(why)
        if with_data != new:
            changed += 1
            new = with_data
        missing_total += changed
        problem_total += len(problems)
        print(f"{f.name}: サイズ・遅延読み込み・記事の情報を{'足す' if args.check else '足した'} {changed}か所"
              + ("" if not problems else " ／ ★" + " ／ ".join(problems)))
        if changed and not args.check:
            f.write_text(new, encoding="utf-8", newline="")
    # 直せなかった物（ファイルの無い画像など）は、必ず失敗として返す
    if problem_total:
        print(f"★直せなかった物が {problem_total} 件あります（上の★の行）")
        return 1
    return 1 if args.check and missing_total else 0


if __name__ == "__main__":
    sys.exit(main())
