"""運営者が実際に行ったスポットだけを、運営者の写真と訪問メモで紹介するページ visited.html を作る（2026-12-09）。

トップは273か所を探す道具で、中身は js が後から書き込む。11月のコアアップデートでトップの順位が落ちた時に、
上位にいたのは写真と文章で選んで紹介する形のページだった。運営者が行った所を自分の写真とメモで紹介する
ページを、Google が最初に読むHTMLにそのまま書いておく。

- 載せるのは spots.json の visited: true の全件。写真（images の1枚目）・写真の説明（captions の1枚目）・
  訪問メモ（visit）・そのスポットが出てくるブログ記事を、生HTMLに書く
- ページ全体をここで作る（手で直さない）。導入の文もこのスクリプトの中にある
- generate_spot_pages.py の最後から呼ばれるので、訪問済みのスポットや写真・メモを足せば自動で追従する。単独でも動く:
    python generate_visited_page.py
"""
import html
import json
import re
from pathlib import Path

from PIL import Image

PROJECT_DIR = Path(__file__).resolve().parent
SPOTS_JSON = PROJECT_DIR / "data" / "spots.json"
OUT = PROJECT_DIR / "visited.html"
BLOG_DIR = PROJECT_DIR / "blog"
INDEX_HTML = PROJECT_DIR / "index.html"

PREF_RE = re.compile(r"^(北海道|東京都|京都府|大阪府|.+?県)")
PREF_SLUG = {"大阪府": "osaka", "兵庫県": "hyogo", "京都府": "kyoto", "滋賀県": "shiga",
             "奈良県": "nara", "和歌山県": "wakayama"}

esc = html.escape


def prefecture(address):
    m = PREF_RE.match(address or "")
    return m.group(1) if m else "その他"


def short_pref(pref):
    return re.sub(r"[府県]$", "", pref)


def place(address):
    """住所から「大阪・堺市西区」の形を作る（js/common.js の spotPlace・generate_theme_pages.py と同じ決まり）"""
    import generate_theme_pages
    return generate_theme_pages.place(address)


def visits(s):
    v = s.get("visit")
    items = v if isinstance(v, list) else ([v] if v else [])
    items = [x for x in items if isinstance(x, dict) and x.get("note")]
    return sorted(items, key=lambda x: str(x.get("date") or ""), reverse=True)   # 新しい訪問から


def month_label(date):
    m = re.match(r"^(\d{4})-(\d{2})", date or "")
    return f"{m.group(1)}年{int(m.group(2))}月" if m else ""


def latest_date(s):
    ds = [x.get("date") or "" for x in visits(s)]
    return max(ds) if ds else ""


def blog_links():
    """スポットID → (記事のファイル名, 題名, 節へ飛べるか)。記事本文の spots/{id}.html へのリンクから拾う"""
    out = {}
    for f in sorted(BLOG_DIR.glob("*.html")):
        if f.name == "index.html":
            continue
        text = f.read_text(encoding="utf-8")
        m = re.search(r'<h1 class="blog-title">(.*?)</h1>', text, re.S)
        if not m:
            continue
        title = re.sub(r"<[^>]+>", "", m.group(1)).strip()
        for sid in set(re.findall(r'spots/([a-z0-9-]+)\.html', text)):
            has_anchor = f'id="spot-{sid}"' in text
            cur = out.get(sid)
            # 同じスポットが2本に出てくる時は、そのスポットの節がある記事を選ぶ
            if cur is None or (has_anchor and not cur[2]):
                out[sid] = (f.name, title, has_anchor)
    return out


def image_size(rel):
    try:
        with Image.open(PROJECT_DIR / rel) as im:
            return im.size
    except OSError:
        return None


def item_html(s, blogs, eager):
    sid = s["id"]
    vs = visits(s)
    date = latest_date(s)
    meta = [esc(place(s.get("address", "")))]
    if date:
        meta.append(f"{month_label(date)}に訪問")
    if "stay-only" in (s.get("tags") or []):
        meta.append("宿泊専用")
    fig = ""
    imgs = s.get("images") or []
    if imgs:
        caps = s.get("captions") or []
        cap = caps[0] if caps else ""
        size = image_size(imgs[0])
        wh = f' width="{size[0]}" height="{size[1]}"' if size else ""
        load = "" if eager else ' loading="lazy"'
        fig = ('\n        <figure class="visited-photo"><img src="{src}" alt="{alt}"{wh}{load} decoding="async">'
               '{figcap}</figure>').format(
            src=esc(imgs[0]), alt=esc(cap or s["name"]), wh=wh, load=load,
            figcap=f"<figcaption>{esc(cap)}</figcaption>" if cap else "")
    if len(vs) > 1:
        memo = "".join('\n        <p class="visited-memo"><span class="visited-memo-date">{}</span>{}</p>'.format(
            month_label(x.get("date")), esc(x["note"])) for x in vs)
    else:
        memo = "".join(f'\n        <p class="visited-memo">{esc(x["note"])}</p>' for x in vs)
    links = [f'<a href="spots/{esc(sid)}.html">駐車場・料金・犬の決まりを見る</a>']
    if sid in blogs:
        fname, title, anchor = blogs[sid]
        href = f"blog/{fname}" + (f"#spot-{sid}" if anchor else "")
        links.append(f'<a href="{esc(href)}">ブログ「{esc(title)}」</a>')
    return (
        f'      <article class="visited-item" id="v-{esc(sid)}">\n'
        f'        <h3 class="visited-name"><a href="spots/{esc(sid)}.html">{esc(s["name"])}</a></h3>\n'
        f'        <p class="visited-meta">{"".join(f"<span>{m}</span>" for m in meta)}</p>{fig}{memo}\n'
        f'        <p class="visited-links">{"".join(links)}</p>\n'
        f'      </article>'
    )


def build(spots):
    visited = [s for s in spots if s.get("visited")]
    blogs = blog_links()
    groups = {}
    for s in visited:
        groups.setdefault(prefecture(s.get("address")), []).append(s)
    order = sorted(groups, key=lambda k: (-len(groups[k]), k))
    n = len(visited)
    total = len(spots)

    toc = "".join('<a href="#pref-{slug}">{name}（{c}）</a>'.format(
        slug=PREF_SLUG.get(p, "other"), name=esc(short_pref(p)), c=len(groups[p])) for p in order)

    sections = []
    first = True
    for p in order:
        items = sorted(groups[p], key=lambda s: latest_date(s), reverse=True)
        body = []
        for s in items:
            body.append(item_html(s, blogs, eager=first))
            first = False
        sections.append(
            '    <section class="visited-group" id="pref-{slug}">\n'
            '      <h2>{name}（{c}か所）</h2>\n{body}\n'
            '    </section>'.format(slug=PREF_SLUG.get(p, "other"), name=esc(short_pref(p)), c=len(items),
                                    body="\n".join(body)))

    ld = {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "name": "運営者が犬と行った関西のお出かけ先",
        "numberOfItems": n,
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": s["name"],
             "url": f"https://wansakansai.com/spots/{s['id']}.html"}
            for i, s in enumerate(s for p in order for s in sorted(groups[p], key=latest_date, reverse=True))
        ],
    }
    ld_json = json.dumps(ld, ensure_ascii=False, indent=2).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")

    # 読み込み番号（?v=）はトップと同じものを使う（CSS・JSを変えて番号を上げた時に、このページだけ古いまま残らないように）
    idx = INDEX_HTML.read_text(encoding="utf-8")
    css_ver = re.search(r'css/style\.css\?v=(\w+)', idx).group(1)
    js_ver = re.search(r'js/common\.js\?v=(\w+)', idx).group(1)

    title = f"運営者が犬と行った関西のお出かけ先{n}か所｜写真と訪問メモ - わんさかんさい"
    desc = (f"関西で犬とお出かけした{n}か所を、運営者が撮った写真と、行ってみて分かったことのメモで紹介します。"
            "ドッグラン・公園・道の駅・カフェ・宿まで、" + "・".join(short_pref(p) for p in order) + "の犬連れスポットです。")

    page = f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <!-- このページは generate_visited_page.py が作る。手で直さない -->
  <meta name="description" content="{esc(desc)}">
  <title>{esc(title)}</title>
  <link rel="canonical" href="https://wansakansai.com/visited.html">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="わんさかんさい">
  <meta property="og:title" content="{esc(title)}">
  <meta property="og:description" content="{esc(desc)}">
  <meta property="og:url" content="https://wansakansai.com/visited.html">
  <meta property="og:image" content="https://wansakansai.com/images/ogp-2026.jpg">
  <meta property="og:locale" content="ja_JP">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:site" content="@wansakansai">
  <meta name="twitter:creator" content="@wansakansai">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;600;700&display=swap" rel="stylesheet">
  <link rel="icon" href="favicon.ico">
  <link rel="icon" type="image/png" sizes="48x48" href="images/favicon-48.png">
  <link rel="icon" type="image/png" sizes="96x96" href="images/favicon-96.png">
  <link rel="icon" type="image/png" sizes="192x192" href="images/favicon-192.png">
  <link rel="apple-touch-icon" href="images/apple-touch-icon.png">
  <link rel="stylesheet" href="css/style.css?v={css_ver}">
  <style>
    .visited-content {{ max-width: 720px; margin: 0 auto; padding: 0 16px 32px; }}
    .visited-content h1 {{ font-size: 1.4rem; line-height: 1.5; color: var(--color-text); margin: 8px 0 16px; }}
    .visited-intro p {{ line-height: 1.85; margin-bottom: 12px; color: var(--color-text); }}
    .visited-intro .visited-note {{ font-size: 0.875rem; color: var(--color-text-light); }}
    .visited-toc {{ display: flex; flex-wrap: wrap; gap: 8px; margin: 20px 0 8px; }}
    .visited-toc a {{ display: inline-flex; align-items: center; min-height: 44px; padding: 0 14px;
      border: 1px solid var(--color-border-strong); border-radius: var(--radius);
      color: var(--color-primary); text-decoration: none; font-weight: 500; }}
    .visited-group {{ scroll-margin-top: 72px; }}
    .visited-group h2 {{ font-size: 1.15rem; color: var(--color-text); margin: 36px 0 4px;
      padding-bottom: 6px; border-bottom: 2px solid var(--color-text); }}
    .visited-item {{ padding: 24px 0; border-bottom: 1px solid var(--color-border); }}
    .visited-name {{ font-size: 1.1rem; line-height: 1.5; margin: 0 0 4px; }}
    .visited-name a {{ color: var(--color-primary); }}
    .visited-meta {{ display: flex; flex-wrap: wrap; column-gap: 1em; font-size: 0.875rem; color: var(--color-text-light); margin: 0 0 12px; }}
    .visited-meta span {{ white-space: nowrap; }}
    .visited-photo {{ margin: 0 0 12px; }}
    .visited-photo img {{ display: block; width: 100%; height: auto; border-radius: var(--radius); }}
    .visited-photo figcaption {{ font-size: 0.8125rem; color: var(--color-text-light); margin-top: 6px; line-height: 1.6; }}
    .visited-memo {{ line-height: 1.85; margin: 0 0 10px; color: var(--color-text); }}
    .visited-memo-date {{ display: block; font-size: 0.8125rem; color: var(--color-text-light); }}
    .visited-links {{ display: flex; flex-direction: column; gap: 2px; margin: 0; font-size: 0.9375rem; }}
    .visited-links a {{ display: inline-flex; align-items: center; min-height: 44px; color: var(--color-primary); }}
    .visited-outro {{ margin-top: 28px; line-height: 1.85; }}
  </style>
  <script type="application/ld+json">
{ld_json}
  </script>
</head>
<body>

  <main class="main-content">
    <div class="visited-content">
      <h1>運営者が犬と行った関西のお出かけ先</h1>
      <div class="visited-intro">
        <p>わんさかんさいに載せている{total}か所のうち、運営者が愛犬のチワワ、こつぶと実際に行った{n}か所をまとめました。写真は運営者が撮ったもので、メモには行ってみて分かったことを書いています。</p>
        <p>料金や営業時間、駐車場、犬の決まりといった詳しい情報は、それぞれのスポットのページに載せています。新しく行った所から順に、府県ごとに並べています。</p>
        <p class="visited-note">メモと写真は訪れた時点のものです。お出かけの前には、営業日や料金を公式サイトでも確かめてください。情報の調べ方は<a href="editorial.html">掲載情報について</a>に書いています。</p>
      </div>
      <nav class="visited-toc" aria-label="府県へ移る">{toc}</nav>
{chr(10).join(sections)}
      <p class="visited-outro">ここに無い所も含めた{total}か所は、<a href="index.html">トップページ</a>で現在地から近い順や条件で探せます。</p>
    </div>
  </main>

  <!-- 静的フッター: クローラーに内部リンクを残すために生HTMLへ置いている。
       表示内容は js/common.js の renderFooter() が同じもので描き直す。 消さないこと。 -->
  <footer class="site-footer">
    <div class="footer-nav">
      <a href="index.html">トップ</a>
      <a href="visited.html">運営者が行った所</a>
      <a href="themes/index.html">テーマ別で探す</a>
      <a href="danger.html">危険情報</a>
      <a href="favorites.html">お気に入り</a>
      <a href="blog/index.html">ブログ</a>
      <a href="about.html">このサイトについて</a>
      <a href="editorial.html">掲載情報について</a>
      <a href="privacy.html">プライバシーポリシー</a>
      <a href="contact.html">お問い合わせ</a>
    </div>
    <div class="footer-social">
      <a href="https://x.com/wansakansai" target="_blank" rel="noopener noreferrer" aria-label="Xでフォロー" class="social-x"><span>@wansakansai</span></a>
    </div>
    <p class="footer-affiliate-note">当サイトはアフィリエイト広告（楽天・じゃらんnet・Amazonなど）を利用しています。</p>
    <p>&copy; 2026 わんさかんさい All rights reserved.</p>
  </footer>
  <script src="js/common.js?v={js_ver}"></script>
  <script>
    renderHeader('visited');
    renderFooter();
  </script>
</body>
</html>
"""
    OUT.write_text(page, encoding="utf-8", newline="\n")
    print(f"visited.html 生成完了: {n}か所（" + "、".join(f"{short_pref(p)} {len(groups[p])}" for p in order) + "）")


def main():
    spots = json.loads(SPOTS_JSON.read_text(encoding="utf-8"))
    spots = spots if isinstance(spots, list) else spots["spots"]
    # generate_spot_pages.py と同じく、犬が入れないスポット（dogSize すべて false）は数えない
    spots = [s for s in spots if not all((s.get("dogSize") or {}).get(k) is False for k in ("small", "medium", "large"))]
    build(spots)


if __name__ == "__main__":
    main()
