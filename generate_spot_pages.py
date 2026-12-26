"""
spots.jsonから各スポット用の静的HTMLを spots/{id}.html として事前生成する。

目的: SEO（canonical問題）解決
- 各ページに正しい canonical / title / description / OGP / JSON-LD を静的に埋め込む
- Googleがレンダリング前のHTMLでも正しくインデックスできる

使い方: python generate_spot_pages.py
スポット追加・編集後に必ず実行する。
"""
import json
import re
import html
import math
import datetime
from pathlib import Path

from generate_theme_pages import city as city_of

BASE_URL = "https://wansakansai.com"
PROJECT_DIR = Path(__file__).resolve().parent
SPOTS_DIR = PROJECT_DIR / "spots"
SPOTS_JSON = PROJECT_DIR / "data" / "spots.json"
MOVED_JSON = PROJECT_DIR / "scripts" / "moved_spots.json"

PREF_RE = re.compile(r"^(大阪府|兵庫県|京都府|奈良県|滋賀県|和歌山県)")

# 一覧ページの表示順（spots/index.html）
PREF_ORDER = ["大阪府", "兵庫県", "京都府", "奈良県", "滋賀県", "和歌山県"]

# 静的内部リンクの本数（各スポットページに載せる「近くのスポット」件数）
NEARBY_COUNT = 6

# ★静的フッター★
# フッターをJSでしか描いていなかったため、about/contact/privacy/blog への内部リンクが
# レンダリング前HTMLに1本も残らず、Googleが一度もクロールしない状態になっていた
# （2026-09-02にSearch Consoleで確認）。生HTMLにリンクを残すのが目的で、
# 表示内容は js/common.js の renderFooter() が同じもので描き直す（二重にはならない）。
# リンク先は SITE_NAV と同じ並び。spots/ 配下なので resolveNavHref と同じく ../ を付ける。
STATIC_FOOTER = """  <!-- 静的フッター: クローラーに内部リンクを残すために生HTMLへ置いている。
       表示内容は js/common.js の renderFooter() が同じもので描き直す。 消さないこと。 -->
  <footer class="site-footer">
    <div class="footer-nav">
      <a href="../index.html">トップ</a>
      <a href="../visited.html">運営者が行った所</a>
      <a href="../themes/index.html">テーマ別で探す</a>
      <a href="../danger.html">危険情報</a>
      <a href="../favorites.html">お気に入り</a>
      <a href="../blog/index.html">ブログ</a>
      <a href="../about.html">このサイトについて</a>
      <a href="../editorial.html">掲載情報について</a>
      <a href="../privacy.html">プライバシーポリシー</a>
      <a href="../contact.html">お問い合わせ</a>
    </div>
    <div class="footer-social">
      <a href="https://x.com/wansakansai" target="_blank" rel="noopener noreferrer" aria-label="Xでフォロー" class="social-x"><span>@wansakansai</span></a>
    </div>
    <p class="footer-affiliate-note">当サイトはアフィリエイト広告（楽天・じゃらんnet・Amazonなど）を利用しています。</p>
    <p>&copy; 2026 わんさかんさい All rights reserved.</p>
  </footer>
"""


def _pref_and_rest(addr: str) -> tuple[str, str]:
    """住所を都道府県とそれ以降に分割。"""
    m = PREF_RE.match(addr or "")
    if not m:
        return ("", addr or "")
    pref = m.group(1)
    rest = (addr or "")[len(pref):]
    return (pref, rest)


def _short_pref(pref: str) -> str:
    return pref.rstrip("府県") if pref else "関西"


def carry_label(spot: dict) -> str:
    """dogArea=carry-only の施設で、犬を運ぶ手段として認められているものの表記。

    既定は「抱っこ・カート」（荒牧バラ公園のように地面に触れなければよい施設）。
    くじらの博物館のように蓋つきキャリーしか認めない施設は carryLabel に「キャリー」と書く。
    認められていない手段を表示すると「カートで入れる」と誤解させるため、施設の決まりに合わせる。
    """
    label = spot.get("carryLabel")
    return label if isinstance(label, str) and label.strip() else "抱っこ・カート"


def limit_labels(spot: dict) -> list[str]:
    """「犬連れOK」だけだと行ってから困る条件（宿泊専用・犬のサイズ）。題名と説明文に出す（2026-12-26・運営者決定）。

    サイズの見方は js/common.js の dogSizeAllows と同じ（false と書いてある時だけ不可。ドッグランだけの制限は数えない）。
    """
    labels = []
    if "stay-only" in (spot.get("tags") or []):
        labels.append("宿泊専用")
    size = spot.get("dogSize") or {}
    if size.get("medium") is False:
        labels.append("小型犬のみ")
    elif size.get("large") is False:
        labels.append("中型犬まで")
    return labels


def build_title(spot: dict) -> str:
    """スポット名｜犬連れOK・特徴（都道府県）- わんさかんさい

    SEO: 「○○ 犬連れ」クエリで上位を狙うため『犬連れOK』を必ず含める。
    全角30文字以内が理想（検索結果で省略されない）。長すぎる場合は特徴を削る。
    """
    pref, _ = _pref_and_rest(spot.get("address", ""))
    pref_short = _short_pref(pref)

    # 優先順位順の特徴リスト
    # dogArea == 'outdoor-only' は「主役が屋内で、犬は屋外エリアのみ」の施設。
    # dogArea == 'carry-only' は「犬を地面に降ろせない」施設（抱っこ・カート・キャリーのみ）。
    # 『犬連れOK』と断定すると現地で断られた読者に無駄足を踏ませるため表記を変える。
    # 『犬連れ』の語は残すので「○○ 犬連れ」クエリでの検索意図は取りこぼさない。
    _dog_area = spot.get("dogArea")
    if _dog_area == "outdoor-only":
        features = ["犬連れは屋外のみ"]
    elif _dog_area == "carry-only":
        features = [f"犬連れは{carry_label(spot)}のみ"]
    else:
        # 条件は「犬連れOK」とひと続きにして、長い名前でも削られないようにする
        features = ["・".join(["犬連れOK"] + limit_labels(spot))]
    dogrun = spot.get("dogRun") or {}
    if dogrun.get("available"):
        features.append("ドッグラン")
    parking = spot.get("parking") or {}
    if parking.get("available"):
        features.append("駐車場無料" if parking.get("free") else "駐車場あり")
    admission = spot.get("admission") or {}
    if admission.get("free"):
        features.append("入場無料")

    suffix = " - わんさかんさい"
    name = spot["name"]
    # 文字数調整: name + ｜ + 特徴 + （県） + suffix が30文字を超えない範囲で特徴を盛る
    for k in range(len(features), 0, -1):
        feat_text = "・".join(features[:k])
        title = f"{name}｜{feat_text}（{pref_short}）{suffix}"
        if len(title) <= 37:  # 検索結果でほぼ表示される範囲
            return title
    return f"{name}｜{features[0]}（{pref_short}）{suffix}"


DESC_MAX = 120   # 検索結果の説明文の長さの目安（字）


def build_description(spot: dict) -> str:
    """スポットの犬連れ情報を120字前後で要約する meta description。

    SEO: 検索結果に表示される説明文。スポット名・特徴・remarks先頭を含める。
    """
    pref, rest = _pref_and_rest(spot.get("address", ""))
    pref_short = _short_pref(pref)

    features = []
    parking = spot.get("parking") or {}
    if parking.get("available") is True:
        features.append("駐車場無料" if parking.get("free") else "駐車場有料")
    dogrun = spot.get("dogRun") or {}
    if dogrun.get("available"):
        dr = "無料ドッグラン" if dogrun.get("free") else "ドッグラン"
        if dogrun.get("separated"):
            dr += "（エリア分離）"
        features.append(dr)
    admission = spot.get("admission") or {}
    if admission.get("free"):
        features.append("入場無料")
    toilet = spot.get("toilet") or {}
    if toilet.get("available"):
        features.append("トイレあり")

    feat_text = "・".join(features) + "。" if features else ""

    # 先頭文だけを分ける。三項演算子を連結の途中に置くと後続の文字列を巻き込むため変数化する。
    if spot.get("dogArea") == "outdoor-only":
        lead = f"{spot['name']}は{pref_short}の犬連れスポット（屋外エリアのみ同伴可）。"
    elif spot.get("dogArea") == "carry-only":
        lead = f"{spot['name']}は{pref_short}の犬連れスポット（{carry_label(spot)}での同伴のみ可）。"
    else:
        limits = "・".join(limit_labels(spot))
        lead = f"{spot['name']}は{pref_short}の犬連れOKスポット{f'（{limits}）' if limits else ''}。"

    # 備考を先頭から、全体が DESC_MAX 字になるまで文ごとに足す（2026-12-26。以前は60字までで、中身の薄い説明になっていた）。
    # 次の文が入りきらず説明がまだ短い時は、読点で切って「…」を付ける
    head = lead + feat_text
    room = DESC_MAX - len(head)
    excerpt = ""
    for s in [x.strip() for x in (spot.get("remarks") or "").split("。") if x.strip()]:
        left = room - len(excerpt)
        if len(s) + 1 > left:
            if left > 30:
                part = s[:left - 1]
                if part.count("（") > part.count("）"):   # 括弧の途中では切らない
                    part = part[:part.rfind("（")] + "、"
                at = part.rfind("、")
                if at >= 12:
                    excerpt += part[:at] + "…"
                elif not excerpt:
                    excerpt = part + "…"
            break
        excerpt += s + "。"
    tail = "アクセス・地図・周辺情報を掲載。"
    text = head + excerpt
    return text + tail if len(text) + len(tail) <= DESC_MAX and not text.endswith("…") else text


def _amenity(name: str, value: bool) -> dict:
    return {
        "@type": "LocationFeatureSpecification",
        "name": name,
        "value": value,
    }


def build_jsonld(spot: dict, url: str, image_url: str = "") -> str:
    """Place構造化データ。リッチリザルト対応のため amenityFeature 等を充実させる。"""
    pref, rest = _pref_and_rest(spot.get("address", ""))

    address: dict = {
        "@type": "PostalAddress",
        "addressCountry": "JP",
    }
    if pref:
        address["addressRegion"] = pref
    if rest:
        address["streetAddress"] = rest

    data = {
        "@context": "https://schema.org",
        "@type": "Place",
        "name": spot["name"],
        "description": (spot.get("remarks") or "").split("。")[0] + "。" if spot.get("remarks") else "",
        "url": url,
        "address": address,
    }
    if image_url:
        data["image"] = image_url
    if spot.get("lat") and spot.get("lng"):
        data["geo"] = {
            "@type": "GeoCoordinates",
            "latitude": spot["lat"],
            "longitude": spot["lng"],
        }

    # 入場無料は Place の正しい項目で書く。priceRange・petsAllowed は店や宿の型だけの項目なので使わない（2026-12-26）
    if (spot.get("admission") or {}).get("free"):
        data["isAccessibleForFree"] = True

    # 公式URL等は sameAs に
    if spot.get("officialUrl"):
        data["sameAs"] = [spot["officialUrl"]]

    # 設備
    amenities = []
    parking = spot.get("parking") or {}
    if parking.get("available"):
        amenities.append(_amenity("駐車場無料" if parking.get("free") else "駐車場", True))
    elif parking.get("available") is False:
        amenities.append(_amenity("駐車場", False))
    dogrun = spot.get("dogRun") or {}
    if dogrun.get("available"):
        dr_name = "無料ドッグラン" if dogrun.get("free") else "ドッグラン"
        amenities.append(_amenity(dr_name, True))
    toilet = spot.get("toilet") or {}
    if toilet.get("available"):
        amenities.append(_amenity("トイレ（洋式）" if toilet.get("western") else "トイレ", True))
    if amenities:
        data["amenityFeature"] = amenities

    # 識別子（aliases等を別名として）
    aliases = spot.get("aliases") or []
    if aliases:
        # ひらがな読み等は alternateName に
        data["alternateName"] = aliases

    # <script> 内に直接埋め込むため、</script> 等でタグが早期終了しないよう
    # < > & を Unicode エスケープする（JSON-LD としての有効性は保たれる）
    dumped = json.dumps(data, ensure_ascii=False)
    return dumped.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def parking_text(spot: dict) -> str:
    p = spot.get("parking") or {}
    if not p.get("available"):
        return "なし"
    return "あり（無料）" if p.get("free") else "あり（有料）"


def toilet_text(spot: dict) -> str:
    t = spot.get("toilet") or {}
    available = t.get("available")
    # available が None は「無い」ではなく「未確認」。断定せず要確認と表示する
    # （調べても公表情報が見つからない施設がある。false と書くと誤情報になる）
    if available is None:
        return "情報なし（要確認）"
    if not available:
        return "なし"
    western = t.get("western")
    # None は洋式/和式が未確認。断定せず「あり」とだけ表示する
    if western is None:
        return "あり"
    return "あり（洋式）" if western else "あり（和式）"


def dogrun_text(spot: dict) -> str:
    d = spot.get("dogRun") or {}
    if not d.get("available"):
        return "なし"
    base = "あり（無料）" if d.get("free") else "あり（有料）"
    if d.get("detail"):
        base += f" / {d['detail']}"
    return base


def admission_text(spot: dict) -> str:
    a = spot.get("admission") or {}
    fee = (a.get("fee") or "").strip()
    if a.get("free"):
        # 入場自体は無料でも fee に駐車場代・一部有料施設などの補足がある場合は捨てずに表示する。
        # fee が既に「無料」を含む場合はそのまま（「無料（〜は無料（〜））」の二重表記を防ぐ）
        if not fee:
            return "無料"
        return fee if "無料" in fee else f"無料（{fee}）"
    return f"有料（{fee}）"


def format_remarks(remarks: str) -> str:
    """spot.jsと同じく30文字以上で改行を入れた整形"""
    if not remarks:
        return ""
    sentences = [s for s in remarks.split("。") if s]
    html_lines = []
    buffer = ""
    for i, s in enumerate(sentences):
        buffer += s + "。"
        if len(buffer) >= 30 or i == len(sentences) - 1:
            html_lines.append(html.escape(buffer))
            buffer = ""
    return "<br>".join(html_lines)


def _distance_km(a: dict, b: dict) -> float:
    """2スポット間の直線距離（km）。ハバサイン公式。"""
    lat1, lng1 = a.get("lat"), a.get("lng")
    lat2, lng2 = b.get("lat"), b.get("lng")
    if None in (lat1, lng1, lat2, lng2):
        return float("inf")
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(h))


def _format_distance(km: float) -> str:
    if km < 1:
        return f"{int(round(km * 1000))}m"
    return f"{km:.1f}km"


def build_nearby_html(spot: dict, all_spots: list) -> str:
    """近くのスポットへの静的リンク。

    ★SEO上の役割★ spots/{id}.html はサイトマップ以外から辿れない孤立ページだと
    Googleが「検出 - インデックス未登録」のまま放置する（2026-08-25に106ページで実際に発生）。
    スポット同士を静的リンクで結び、クロール経路を作るためのブロック。
    spot.js が #spotDetail を innerHTML で描き直すため、JS実行後はJS版の表示に置き換わる
    （＝見た目は従来どおり。この静的版はレンダリング前のHTMLをbotに読ませるためのもの）。
    """
    others = [s for s in all_spots if s.get("id") != spot.get("id")]
    ranked = sorted(others, key=lambda s: _distance_km(spot, s))
    nearby = [s for s in ranked[:NEARBY_COUNT] if _distance_km(spot, s) != float("inf")]
    if not nearby:
        return ""

    cards = []
    for s in nearby:
        sid = html.escape(s["id"])
        nm = html.escape(s["name"])
        dist = html.escape(_format_distance(_distance_km(spot, s)))
        cards.append(
            f'<a href="{sid}.html" class="nearby-spot-card">'
            f'<span class="nearby-spot-name">{nm}</span>'
            f'<span class="nearby-spot-dist">{dist}</span></a>'
        )
    return f'''<div class="nearby-spots">
          <h3>近くのスポット</h3>
          {"".join(cards)}
        </div>'''


BLOG_DIR = PROJECT_DIR / "blog"
_BLOG_SPOT_RE = re.compile(r'spots/([a-z0-9-]+)\.html')
_BLOG_H1_RE = re.compile(r'<h1 class="blog-title">(.*?)</h1>', re.S)
_BLOG_META_RE = re.compile(r'<p class="blog-meta">(.*?)</p>', re.S)
_BLOG_OGIMG_RE = re.compile(r'<meta property="og:image" content="([^"]+)"')
_BLOG_DATE_RE = re.compile(r'(\d{4})年(\d{1,2})月(\d{1,2})日')


def load_blog_index() -> dict:
    """ブログ記事を読み、「スポットID → そのスポットへリンクしている記事の一覧」を作る（2026-09-25導入）。

    ★なぜ自動で拾うか★ 記事を書いてスポットへリンクすれば、このスクリプトを流すだけで
    スポット側にも記事へのリンクが出る。対応表を手で持つと、記事を足した時に書き忘れる。
    blog/index.html（一覧）と blog/drafts/（下書き）は対象外。
    """
    index: dict = {}
    if not BLOG_DIR.is_dir():
        return index
    for f in sorted(BLOG_DIR.glob("*.html")):
        if f.stem == "index":
            continue
        text = f.read_text(encoding="utf-8")
        m_title = _BLOG_H1_RE.search(text)
        if not m_title:
            continue
        title = re.sub(r"<[^>]+>", "", m_title.group(1)).strip()
        m_meta = _BLOG_META_RE.search(text)
        meta = re.sub(r"<[^>]+>", "", m_meta.group(1)).strip() if m_meta else ""
        m_date = _BLOG_DATE_RE.search(meta)
        sort_key = (int(m_date.group(1)), int(m_date.group(2)), int(m_date.group(3))) if m_date else (0, 0, 0)
        m_img = _BLOG_OGIMG_RE.search(text)
        img = m_img.group(1) if m_img else ""
        if img.startswith(BASE_URL + "/"):
            img = "../" + img[len(BASE_URL) + 1:]
        elif not img.startswith("../images/"):
            img = ""  # サイト外の画像は使わない
        # 訪問日の部分だけを出す（「/ 1日目: 雨…」のような天気の補足は長いので省く）
        visit = meta.split("/")[0].strip()
        for sid in sorted(set(_BLOG_SPOT_RE.findall(text))):
            # 記事の中でそのスポットを書いた節の見出しに id="spot-{スポットID}" があれば、そこへ直接飛ばす
            # （1本の記事に複数のスポットが出るため。無ければ記事の先頭）
            anchor = f"spot-{sid}" if f'id="spot-{sid}"' in text else ""
            entry = {"slug": f.stem, "title": title, "visit": visit, "img": img, "sort": sort_key, "anchor": anchor}
            index.setdefault(sid, []).append(entry)
    for sid in index:
        index[sid].sort(key=lambda e: e["sort"], reverse=True)
    return index


def build_blog_links_html(spot: dict, blog_index: dict) -> str:
    """このスポットが登場するブログ記事への静的リンク（2026-09-25導入・ユーザー提案）。

    #spotDetail の外に置くので spot.js の描き直しで消えない。生HTMLにリンクが残り、
    表示時は spot.js が「近くのスポット」の手前へ移す。記事が無いスポットでは何も出さない。
    """
    blogs = blog_index.get(spot.get("id"), [])
    if not blogs:
        return ""
    cards = []
    for b in blogs:
        img = (f'<img src="{html.escape(b["img"])}" alt="" class="spot-blog-img" loading="lazy">'
               if b["img"] else "")
        visit = f'<span class="spot-blog-meta">{html.escape(b["visit"])}</span>' if b["visit"] else ""
        frag = f'#{html.escape(b["anchor"])}' if b.get("anchor") else ""
        cards.append(
            f'<a href="../blog/{html.escape(b["slug"])}.html{frag}" class="spot-blog-card">{img}'
            f'<span class="spot-blog-body"><span class="spot-blog-title">{html.escape(b["title"])}</span>{visit}</span></a>'
        )
    return f'''<section class="spot-blogs" id="spotBlogs">
      <h3>このスポットに行った記事（ブログ）</h3>
      {"".join(cards)}
    </section>'''


def ja_date(iso) -> str:
    """'2026-10-03' → '2026年10月3日'。形が違えば空文字（表示しない）。js/spot.js の jaDate と同じ"""
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(iso or ""))
    return f"{int(m.group(1))}年{int(m.group(2))}月{int(m.group(3))}日" if m else ""


def build_visit_html(spot: dict) -> str:
    """運営者の訪問メモ（2026-10-10）。visit は {date, note} かその配列。js/spot.js の visitMemoHtml と同じ形にすること"""
    v = spot.get("visit")
    items = v if isinstance(v, list) else ([v] if isinstance(v, dict) else [])
    items = sorted([x for x in items if isinstance(x, dict) and x.get("note")], key=lambda x: str(x.get("date") or ""), reverse=True)
    if not items:
        return ""
    parts = []
    for x in items:
        d = ja_date(x.get("date"))
        if d:
            parts.append(f'<p class="detail-visit-date">{d}に愛犬と訪問</p>')
        parts.append(f'<p class="detail-visit-note">{html.escape(x["note"])}</p>')
    # 運営者が行ったほかの場所の一覧へ（2026-12-09。js/spot.js の visitMemoHtml と同じ）
    parts.append('<p class="detail-visit-more"><a href="../visited.html">運営者が行ったほかの場所も見る（写真と訪問メモ）</a></p>')
    return '<div class="detail-visit">\n          <h3>運営者の訪問メモ</h3>\n          ' + "\n          ".join(parts) + "\n        </div>"


def build_checked_html(spot: dict) -> str:
    """掲載情報の最終確認日（2026-10-10）。js/spot.js の lastCheckedHtml と同じ形にすること"""
    d = ja_date(spot.get("lastChecked"))
    if not d:
        return ""
    return f'<p class="detail-checked">掲載情報の最終確認：{d}</p>'


def build_body_content(spot: dict, all_spots: list = None) -> str:
    """SEO的にbotがクロール時に読み取れる本文HTML（spot.jsが上書きするが、初期表示でも有意義）"""
    name = html.escape(spot["name"])
    address = html.escape(spot.get("address", ""))
    visited = '<img src="../images/stamp-visited.png" alt="運営者が訪問済み" class="detail-visited-stamp">' if spot.get("visited") else ""

    images = spot.get("images") or ([spot["imageUrl"]] if spot.get("imageUrl") else [])
    gallery_html = ""
    if images:
        first_img = html.escape("../" + images[0])
        # 写真の説明文（2026-10-13）。js/spot.js と同じく、1枚目の説明を alt と写真の下に出す
        caps = spot.get("captions") if isinstance(spot.get("captions"), list) else []
        cap0 = caps[0].strip() if caps and isinstance(caps[0], str) else ""
        cap_html = f'\n          <p class="spot-gallery-caption" id="galleryCaption">{html.escape(cap0)}</p>' if caps else ""
        # 小さい写真の列も最初から書く（js があとから足すと、下の本文が押し下げられるため）
        thumbs_html = ""
        if len(images) > 1:
            thumbs_html = '\n          <div class="spot-gallery-thumbs">' + "".join(
                '<a href="{}"><img src="{}" onerror="this.onerror=null;this.src=this.src.replace(\'/thumb/\',\'/\')" alt="" width="72" height="54" class="spot-gallery-thumb{}"></a>'.format(
                    html.escape("../" + i), html.escape("../" + thumb_path(i)), " active" if n == 0 else "") for n, i in enumerate(images)) + "</div>"
        gallery_html = f'''<div class="spot-gallery">
          <div class="spot-gallery-main">
            <img src="{first_img}" alt="{html.escape(cap0) if cap0 else name}" class="spot-gallery-img" id="galleryMainImg" width="1200" height="900">
          </div>{cap_html}{thumbs_html}
        </div>'''

    official = ""
    if spot.get("officialUrl"):
        url_e = html.escape(spot["officialUrl"])
        display = spot["officialUrl"].replace("https://", "").replace("http://", "").rstrip("/")
        official = f'''<div class="detail-info-item">
            <span class="detail-info-label">公式HP</span>
            <span class="detail-info-value"><a href="{url_e}" target="_blank" rel="noopener noreferrer">{html.escape(display)}</a></span>
          </div>'''

    # 有料の項目が1つでもあれば料金の注記を出す（駐車場・入場料・ドッグラン）。
    # 料金は改定されるので、掲載値がいつ時点のものかを明示して公式へ誘導する。
    # js/spot.js の hasPaidInfo と同じ条件にすること（片方だけ変えると表示が食い違う）
    _p = spot.get("parking") or {}
    _a = spot.get("admission") or {}
    _d = spot.get("dogRun") or {}
    has_paid_info = (
        (_p.get("available") and _p.get("free") is False)
        or _a.get("free") is False
        or (_d.get("available") and _d.get("free") is False)
    )
    fee_note = ""
    if has_paid_info:
        fee_note = '<p class="detail-fee-note">掲載時点の料金です。最新の料金は公式サイトでご確認ください。</p>'

    # 期限付きの情報（工事・イベント期間の運用など）。until を過ぎたものは出力しない。
    # js/spot.js の activeTemps と同じ条件にすること。
    # 静的HTMLは生成した日の判定なので、期限切れの検出は scripts/check_spot_expiry.py が
    # 毎日行い、見つかったら再生成して取り除く（表示の主体は spot.js 側）
    temp_note = ""
    _temps = spot.get("temporary")
    if isinstance(_temps, dict):
        _temps = [_temps]
    if isinstance(_temps, list):
        _today_iso = datetime.date.today().isoformat()
        _lines = []
        for _t in _temps:
            if not isinstance(_t, dict):
                continue
            _note = _t.get("note")
            _until = _t.get("until")
            if not _note or not isinstance(_until, str):
                continue
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", _until) or _until < _today_iso:
                continue
            _y, _m, _d = _until.split("-")
            _label = f"{int(_y)}年{int(_m)}月{int(_d)}日"
            _short = f"{int(_m)}月{int(_d)}日"
            # note が既にその日付を含む（予告型）なら末尾の「（〜まで）」を付けない。
            # js/spot.js の untilSuffix と同じ条件にすること
            _suffix = "" if (_label in _note or _short in _note) else f"（{_label}まで）"
            _lines.append(
                f'<p class="detail-temp-note">{html.escape(_note)}{_suffix}</p>'
            )
        if _lines:
            temp_note = '<div class="detail-temp">' + "".join(_lines) + "</div>"

    # 犬のサイズの札（2026-09-21）。dogSize は「そのサイズの犬がスポットの目的を果たせるか」で、
    # false のものだけ「入れない」。ドッグランだけの制限は dogRun.maxSize に分けて持つ。
    # js/spot.js の同じ判定と揃えること。
    _ds = spot.get("dogSize") or {}
    _dr = spot.get("dogRun") or {}
    _warns = []
    if "stay-only" in (spot.get("tags") or []):
        _warns.append("宿泊専用（日帰りでは利用できません）")
    if all(_ds.get(k) is False for k in ("small", "medium", "large")):
        # 犬が入れない施設。main() で生成を止めているのでここには来ないはずだが、来ても「小型犬のみ」とは出さない
        _warns.append("犬は入れません（全サイズ不可）")
    else:
        if spot.get("dogArea") == "carry-only":
            _warns.append(f"{carry_label(spot)}のみ（犬を地面に降ろせません）")
        elif spot.get("dogArea") == "outdoor-only":
            _warns.append("犬は屋外のみ（建物の中には入れません）")
        if _ds.get("medium") is False:
            _warns.append("小型犬のみ入場可（中型犬・大型犬は不可）")
        elif _ds.get("large") is False:
            _warns.append("中型犬まで入場可（大型犬は不可）")
    _max = _dr.get("maxSize") if _dr.get("available") else None
    if _max == "small":
        _warns.append("ドッグランは小型犬のみ（施設自体は全サイズ可）")
    elif _max == "medium":
        _warns.append("ドッグランは中型犬まで（大型犬は不可）")
    warn = "".join(f'<div class="detail-warn">{html.escape(w)}</div>' for w in _warns)

    # 条件付きのブロックは、空のものを行ごと落としてから繋ぐ。
    # テンプレートに1行ずつ並べると、出番のないスポットに空行だけが残り、
    # ブロックを1つ増やすたび全263ページに無意味な差分が出るため
    extra_blocks = "\n        ".join(b for b in (fee_note, temp_note, warn) if b)

    remarks_html = ""
    if spot.get("remarks"):
        remarks_html = f'''<div class="detail-remarks">
          <h3>備考・犬連れでのポイント</h3>
          <p>{format_remarks(spot["remarks"])}</p>
        </div>'''

    return f'''<div class="spot-detail">
        {gallery_html}
        <div class="spot-detail-header">
          {visited}
          <h1 class="spot-detail-title">{name}</h1>
        </div>
        <p class="spot-detail-address">{address}</p>
        {build_wait_html(spot)}

        <div class="detail-info-list">
          <div class="detail-info-item">
            <span class="detail-info-label">駐車場</span>
            <span class="detail-info-value">{html.escape(parking_text(spot))}</span>
          </div>
          <div class="detail-info-item">
            <span class="detail-info-label">トイレ</span>
            <span class="detail-info-value">{html.escape(toilet_text(spot))}</span>
          </div>
          <div class="detail-info-item">
            <span class="detail-info-label">ドッグラン</span>
            <span class="detail-info-value">{html.escape(dogrun_text(spot))}</span>
          </div>
          <div class="detail-info-item">
            <span class="detail-info-label">入場料</span>
            <span class="detail-info-value">{html.escape(admission_text(spot))}</span>
          </div>
          {official}
        </div>

        {extra_blocks}
        {remarks_html}
        {"".join(b for b in (build_visit_html(spot), build_checked_html(spot)) if b)}
        {build_nearby_html(spot, all_spots or [])}
      </div>'''


def build_wait_html(spot: dict) -> str:
    """お気に入りのボタンと地図の場所を、js が動く前から取っておく（2026-12-26）。
    js があとから入れると、駐車場などの欄が350pxほど押し下げられるため。形は js/spot.js と同じ。
    地図そのものは js が入れる。データを読めなかった時は js が data-wait の付いた物を消す"""
    js = (PROJECT_DIR / "js" / "common.js").read_text(encoding="utf-8")
    heart = re.search(r"const HEART_ICON = '(<svg.*?</svg>)'", js).group(1)
    out = f'<button class="detail-fav-btn" data-wait disabled>\n          {heart}<span>お気に入りに追加</span>\n        </button>'
    pk = spot.get("parking") or {}
    pin = isinstance(pk.get("lat"), (int, float)) and isinstance(pk.get("lng"), (int, float))
    lat, lng = (pk["lat"], pk["lng"]) if pin else (spot.get("lat"), spot.get("lng"))
    if isinstance(lat, (int, float)) and isinstance(lng, (int, float)):
        note = "地図のピンは駐車場の位置" if pin else "地図のピンはスポットのおおよその位置"
        out += f'''
        <div class="spot-map" data-wait></div>
        <p class="spot-map-note">
          <span data-wait>{note}</span>
          <a class="spot-map-link" href="https://www.google.com/maps/search/?api=1&amp;query={lat}%2C{lng}" target="_blank" rel="noopener">Googleマップで開く</a>
        </p>'''
    return out


def build_html(spot: dict, all_spots: list = None, blog_index: dict = None) -> str:
    sid = spot["id"]
    url = f"{BASE_URL}/spots/{sid}.html"
    title = build_title(spot)
    desc = build_description(spot)
    images = spot.get("images") or ([spot["imageUrl"]] if spot.get("imageUrl") else [])
    og_image = f"{BASE_URL}/{images[0]}" if images else f"{BASE_URL}/images/ogp-2026.jpg"
    jsonld_image = og_image if images else ""  # OGP fallback画像は構造化データには含めない
    jsonld = build_jsonld(spot, url, jsonld_image)
    body_content = build_body_content(spot, all_spots)
    blog_links = build_blog_links_html(spot, blog_index or {})

    title_e = html.escape(title)
    desc_e = html.escape(desc)
    sid_e = html.escape(sid)
    total_spots = len(all_spots) if all_spots else 0

    return f'''<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="description" content="{desc_e}">
  <title>{title_e}</title>
  <link rel="canonical" href="{url}">
  <meta property="og:type" content="article">
  <meta property="og:site_name" content="わんさかんさい">
  <meta property="og:title" content="{title_e}">
  <meta property="og:description" content="{desc_e}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{html.escape(og_image)}">
  <meta property="og:locale" content="ja_JP">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:site" content="@wansakansai">
  <meta name="twitter:creator" content="@wansakansai">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;600;700&display=swap" rel="stylesheet">
  <link rel="icon" href="../favicon.ico">
  <link rel="icon" type="image/png" sizes="48x48" href="../images/favicon-48.png">
  <link rel="icon" type="image/png" sizes="96x96" href="../images/favicon-96.png">
  <link rel="icon" type="image/png" sizes="192x192" href="../images/favicon-192.png">
  <link rel="apple-touch-icon" href="../images/apple-touch-icon.png">
  <link rel="stylesheet" href="../css/style.css?v=2026122610">
  <script type="application/ld+json">{jsonld}</script>
</head>
<body>

  <main class="main-content">
    <a href="../index.html" class="back-link"><svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M11 3.5 5.5 9l5.5 5.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>スポット一覧に戻る</a>
    <div id="spotDetail">
      {body_content}
    </div>
    {blog_links}
    <p class="all-spots-link"><a href="index.html">関西の犬連れスポット一覧（全{total_spots}件）を見る</a></p>
  </main>

{STATIC_FOOTER}
  <script>window.WANSAKA_SPOT_ID = "{sid_e}";</script>
  <noscript><style>[data-wait] {{ display: none !important; }}</style></noscript>
  <script>function wskFail() {{ document.querySelectorAll("[data-wait]").forEach(function (e) {{ e.remove(); }}); }}</script>
  <script src="../js/common.js?v=2026122610" onerror="wskFail()"></script>
  <script src="../js/spot.js?v=2026122610" onerror="wskFail()"></script>
</body>
</html>
'''


def build_index_html(spots: list) -> str:
    """spots/index.html — 全スポットの静的一覧ページ。

    ★SEO上の役割★ トップページのスポット一覧は app.js がJSで描画するため、
    レンダリング前のHTMLには spots/*.html へのリンクが1本も無かった。
    その結果Googleが全スポットページを孤立ページ扱いし、サイトマップで検出しても
    インデックスしない状態になっていた（2026-08-25時点で106ページが「検出 - インデックス未登録」）。
    このページが全スポットへの静的リンクを持つクロール経路のハブになる。
    """
    groups: dict[str, list] = {p: [] for p in PREF_ORDER}
    others: list = []
    for s in spots:
        pref, _ = _pref_and_rest(s.get("address", ""))
        if pref in groups:
            groups[pref].append(s)
        else:
            others.append(s)

    sections = []
    for pref in PREF_ORDER:
        items = sorted(groups[pref], key=lambda s: s["name"])
        if not items:
            continue
        links = []
        for s in items:
            sid = html.escape(s["id"])
            nm = html.escape(s["name"])
            city = html.escape(city_of(s.get("address", "")))
            links.append(
                f'<li><a href="{sid}.html">{nm}</a><span class="all-spots-city">{city}</span></li>'
            )
        sections.append(
            f'''<section class="all-spots-group">
        <h2>{html.escape(pref)}（{len(items)}件）</h2>
        <ul class="all-spots-list">
          {"".join(links)}
        </ul>
      </section>'''
        )

    if others:
        links = []
        for s in sorted(others, key=lambda s: s["name"]):
            sid = html.escape(s["id"])
            nm = html.escape(s["name"])
            links.append(f'<li><a href="{sid}.html">{nm}</a></li>')
        sections.append(
            f'''<section class="all-spots-group">
        <h2>その他（{len(others)}件）</h2>
        <ul class="all-spots-list">
          {"".join(links)}
        </ul>
      </section>'''
        )

    total = len(spots)
    url = f"{BASE_URL}/spots/index.html"
    title = f"関西の犬連れスポット一覧（全{total}件）- わんさかんさい"
    desc = (
        f"大阪・兵庫・京都・奈良・滋賀・和歌山の犬連れOKスポット全{total}件を府県別にまとめた一覧。"
        "ドッグラン・公園・海辺・道の駅など、愛犬と行ける場所を一覧から探せます。"
    )
    title_e = html.escape(title)
    desc_e = html.escape(desc)

    return f'''<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="description" content="{desc_e}">
  <title>{title_e}</title>
  <link rel="canonical" href="{url}">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="わんさかんさい">
  <meta property="og:title" content="{title_e}">
  <meta property="og:description" content="{desc_e}">
  <meta property="og:url" content="{url}">
  <meta property="og:image" content="{BASE_URL}/images/ogp-2026.jpg">
  <meta property="og:locale" content="ja_JP">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:site" content="@wansakansai">
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;600;700&display=swap" rel="stylesheet">
  <link rel="icon" href="../favicon.ico">
  <link rel="icon" type="image/png" sizes="48x48" href="../images/favicon-48.png">
  <link rel="icon" type="image/png" sizes="96x96" href="../images/favicon-96.png">
  <link rel="icon" type="image/png" sizes="192x192" href="../images/favicon-192.png">
  <link rel="apple-touch-icon" href="../images/apple-touch-icon.png">
  <link rel="stylesheet" href="../css/style.css?v=2026122610">
</head>
<body>

  <main class="main-content">
    <a href="../index.html" class="back-link"><svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M11 3.5 5.5 9l5.5 5.5" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>トップページに戻る</a>
    <h1 class="all-spots-title">関西の犬連れスポット一覧</h1>
    <p class="all-spots-lead">
      掲載中の全{total}件を府県別に並べています。現在地から近い順に探す場合は
      <a href="../index.html">トップページ</a>、目的や季節から探す場合は
      <a href="../themes/index.html">テーマ別まとめ</a>をご利用ください。
    </p>
    {"".join(sections)}
  </main>

{STATIC_FOOTER}
  <script src="../js/common.js?v=2026122610"></script>
  <script>
    renderHeader('spots');
    renderFooter();
  </script>
</body>
</html>
'''


def thumb_path(image):
    folder, _, name = image.rpartition("/")
    return folder + "/thumb/" + name


def make_thumbs(spots):
    """スポットの写真の小さい版（240x180）を images/spots/{フォルダ}/thumb/ に作る（2026-12-26）。
    72x54 の見出しのために元の写真（1枚約300KB）を全部読んでいたため。無い物・古い物だけ作り、使わなくなった物は数えて知らせる"""
    want, made = set(), 0
    for s in spots:
        for img in s.get("images") or []:
            src, dst = PROJECT_DIR / img, PROJECT_DIR / thumb_path(img)
            want.add(dst)
            if not src.is_file() or (dst.is_file() and dst.stat().st_mtime >= src.stat().st_mtime):
                continue
            from PIL import Image
            dst.parent.mkdir(exist_ok=True)
            with Image.open(src) as im:
                im.convert("RGB").resize((240, 180), Image.LANCZOS).save(dst, "JPEG", quality=80)
            made += 1
    old = [p for p in (PROJECT_DIR / "images" / "spots").glob("*/thumb/*") if p not in want]
    if made:
        print(f"小さい写真を作った: {made}枚（images/ もコミットする）")
    if old:
        print("★使っていない小さい写真: " + ", ".join(p.relative_to(PROJECT_DIR).as_posix() for p in old))


def write_top(spots):
    """トップの生HTMLに、件数と府県のボタンを書く（2026-12-26）。
    js があとから入れると一覧が約100px下がるため。形と並びは js/app.js の prefButtonsHTML と同じ"""
    from generate_theme_pages import prefecture
    counts = {}
    for s in spots:
        p = prefecture(s.get("address"))
        if p != "その他":
            counts[p] = counts.get(p, 0) + 1
    btns = "".join('<button type="button" class="filter-btn pref-btn" data-pref="{}" aria-pressed="false" disabled>{}<span class="pref-n">{}</span></button>'.format(
        p, re.sub(r"[府県]$", "", p), n) for p, n in counts.items())
    top = PROJECT_DIR / "index.html"
    text = old = top.read_bytes().decode("utf-8")
    for pat, new in ((r'(<div id="prefSection"[^>]*>).*?(</div>)', btns),
                     (r"(<span data-total>)\d*(</span>)", str(len(spots))),
                     (r"(<span data-visited>)\d*(</span>)", str(sum(1 for s in spots if s.get("visited")))),
                     (r'(<p id="spotCount"[^>]*>).*?(</p>)', "<b>{}</b>件".format(len(spots)))):
        text, n = re.subn(pat, lambda m: m.group(1) + new + m.group(2), text, count=1, flags=re.S)
        if n != 1:
            raise SystemExit("★index.html に書き込む場所が無い: " + pat)
    if text != old:
        top.write_bytes(text.encode("utf-8"))
        print("index.html の件数・府県のボタンを直した（index.html もコミットする）")


def reopened_blog_notes(spots):
    """ブログに書いた「ドッグランは今は利用できない」を、戻す時が来た物だけ返す（2026-12-26）。
    記事に <!-- 復旧したら戻す:dogrun:スポットID … --> の印を置いておくと、
    spots.json のドッグランが「あり」に戻った時に知らせる。戻したら印ごと消す"""
    ok = {s["id"] for s in spots if (s.get("dogRun") or {}).get("available") is True}
    found = []
    for p in sorted((PROJECT_DIR / "blog").glob("*.html")):
        ids = set(re.findall(r"<!-- 復旧したら戻す:dogrun:([a-z0-9-]+)", p.read_text(encoding="utf-8")))
        found += [(p.name, sid) for sid in sorted(ids & ok)]
    return found


def write_moved(spots):
    """掲載をやめたスポットの元のアドレスから、代わりのページへ案内する（2026-12-26）。
    検索・X・お気に入りの古いリンクから来た人を「見つかりません」にしないため。
    案内先は scripts/moved_spots.json（スポットID → サイトの根からのパス）"""
    if not MOVED_JSON.exists():
        return
    ids = {s["id"] for s in spots}
    for sid, to in json.loads(MOVED_JSON.read_text(encoding="utf-8")).items():
        if sid in ids:
            print("★掲載中のスポットに案内先が残っている（案内は作らない）: " + sid)
            continue
        page, _, frag = to.partition("#")
        target = PROJECT_DIR / page
        if not target.is_file() or (frag and f'id="{frag}"' not in target.read_text(encoding="utf-8")):
            print("★案内先が見つからない（案内は作らない）: {} -> {}".format(sid, to))
            continue
        h = html.escape("../" + to)
        (SPOTS_DIR / f"{sid}.html").write_text(f"""<!DOCTYPE html>
<html lang="ja">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>ページを移動しました - わんさかんさい</title>
  <link rel="canonical" href="https://wansakansai.com/{html.escape(page)}">
  <meta http-equiv="refresh" content="0; url={h}">
</head>
<body>
  <p>このスポットの掲載は終わりました。<a href="{h}">運営者が行った時のブログ記事を読む</a></p>
</body>
</html>
""", encoding="utf-8", newline="\n")
        print("掲載をやめたスポットの案内: spots/{}.html -> {}".format(sid, to))


def main():
    with open(SPOTS_JSON, encoding="utf-8") as f:
        spots = json.load(f)

    SPOTS_DIR.mkdir(parents=True, exist_ok=True)

    # 既存の html ファイルをクリア（spots.jsonに無いスポットの古いファイル削除）
    # index.html は全スポット一覧ページなので削除対象から除外する
    existing_ids = {s["id"] for s in spots}
    # 掲載をやめた後の案内ページ（write_moved が作り直す）は消さず、削除の件数にも数えない
    moved_ids = set(json.loads(MOVED_JSON.read_text(encoding="utf-8"))) if MOVED_JSON.exists() else set()
    deleted = 0
    for f in SPOTS_DIR.glob("*.html"):
        if f.stem == "index":
            continue
        if f.stem not in existing_ids and f.stem not in moved_ids:
            f.unlink()
            deleted += 1

    # ★犬が入れないスポットは公開しない（2026-09-28）★
    # dogSize が small/medium/large すべて false ＝ どのサイズの犬も目的を果たせない。
    # 掲載ルール上そもそも載せない施設だが、自動タスクが「犬禁止を確認した」時に削除ではなく
    # 値だけ false にして人の判断待ちにするため、この状態が spots.json に入りうる。
    # 表示側は「中型犬が不可なら小型犬のみ入場可」と出す作りなので、そのまま生成すると
    # 犬禁止の公園に「小型犬のみ入場可」の札が出る（2026-09-28 小目津公園で実際に本番に出た）。
    # ここで止める。生成せず、既存のページも消し、一覧・近くのスポット・sitemap からも外す。
    no_dog = [s for s in spots if all((s.get("dogSize") or {}).get(k) is False for k in ("small", "medium", "large"))]
    if no_dog:
        for s in no_dog:
            print("★犬が入れない（dogSize すべて false）ため公開しない: {} {}".format(s["id"], s["name"]))
            f = SPOTS_DIR / f"{s['id']}.html"
            if f.exists():
                f.unlink()
                print("   既存のページを消した: spots/{}.html".format(s["id"]))
        spots = [s for s in spots if s not in no_dog]
        existing_ids = {s["id"] for s in spots}

    write_moved(spots)
    make_thumbs(spots)
    write_top(spots)
    blog_index = load_blog_index()
    generated = 0
    for spot in spots:
        out = SPOTS_DIR / f"{spot['id']}.html"
        out.write_text(build_html(spot, spots, blog_index), encoding="utf-8", newline="\n")
        generated += 1
    unknown = sorted(sid for sid in blog_index if sid not in existing_ids)
    if unknown:
        # 記事が存在しないスポットへリンクしている（スポットの削除・ID変更の取り残し）
        print("★ブログが、存在しないスポットにリンクしている: " + ", ".join(unknown))
    for name, sid in reopened_blog_notes(spots):
        print("★ブログの文を戻す時が来た: blog/{} の「ドッグランは今は利用できない」（{} のドッグランが「あり」に戻った）".format(name, sid))
    print("ブログ記事から逆リンクを出したスポット: {}件".format(sum(1 for s in spots if s["id"] in blog_index)))
    # トップページのタイトル・説明文は「270か所以上」のように件数の下限を書いている（2026-09-25）。
    # スポットを削除して下回ると嘘になるので、再生成のたびに点検する
    top = PROJECT_DIR / "index.html"
    if top.is_file():
        claims = [int(n) for n in re.findall(r"(\d+)か所以上", top.read_text(encoding="utf-8"))]
        if claims and len(spots) < max(claims):
            print("★トップページに「{}か所以上」とあるが、スポットは{}件しかない。index.html の title・description・og・構造化データを直すこと".format(max(claims), len(spots)))

    (SPOTS_DIR / "index.html").write_text(
        build_index_html(spots), encoding="utf-8", newline="\n"
    )

    print(
        f"spots/ 生成完了: {generated}件 + 一覧ページ1件"
        + (f" (削除: {deleted}件)" if deleted else "")
    )

    # テーマ別まとめページの一覧も、同じスポットから作り直す（2026-10-04）
    import generate_theme_pages
    generate_theme_pages.build(spots)

    # 運営者が行ったスポットを写真と訪問メモで紹介するページ visited.html も作り直す（2026-12-09）
    import generate_visited_page
    generate_visited_page.build(spots)


if __name__ == "__main__":
    main()
