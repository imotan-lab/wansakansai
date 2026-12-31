// 全文を段落に分ける。descriptionは改行なしの一続きなので、句点で区切って
// 110字を目安にまとめる。文の途中では切らない
// 各段落は中でescapeHtmlを通しているため、呼び出し側はそのまま埋め込んでよい
function paragraphize(text) {
  const sentences = String(text || '').split('。').map(s => s.trim()).filter(Boolean);
  if (sentences.length === 0) return '';
  const paras = [];
  let buf = '';
  for (const s of sentences) {
    buf += s + '。';
    if (buf.length >= 110) { paras.push(buf); buf = ''; }
  }
  if (buf) {
    // 最後が短すぎる場合は前の段落にくっつける（1行だけの段落を作らない）
    if (paras.length > 0 && buf.length < 40) paras[paras.length - 1] += buf;
    else paras.push(buf);
  }
  return paras.map(p => '<p class="danger-card-desc">' + escapeHtml(p) + '</p>').join('');
}

// "2026-10-03" → "2026年10月3日"。形が違えば空文字（表示しない）
function jaDate(iso) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(iso || ''));
  return m ? `${Number(m[1])}年${Number(m[2])}月${Number(m[3])}日` : '';
}

// 運営者の訪問メモ（2026-10-10）。visit は {date, note} か、その配列（新しい訪問を先に表示）。
// generate_spot_pages.py の build_visit_html と同じ形にすること
function visitMemoHtml(spot) {
  const list = sortedVisits(spot);
  if (!list.length) return '';
  return `
    <div class="detail-visit">
      <h3>運営者の訪問メモ</h3>
      ${list.map(v => `
        ${jaDate(v.date) ? `<p class="detail-visit-date">${jaDate(v.date)}に愛犬と訪問</p>` : ''}
        <p class="detail-visit-note">${escapeHtml(v.note)}</p>
      `).join('')}
      <p class="detail-visit-more"><a href="${getBasePath()}visited.html">運営者が行ったほかの場所も見る（写真と訪問メモ）</a></p>
    </div>`;
}

// 掲載情報の最終確認日（2026-10-10）。スポット更新タスクが公式を見直した日。
// generate_spot_pages.py の build_checked_html と同じ形にすること
function lastCheckedHtml(spot) {
  const d = jaDate(spot.lastChecked);
  if (!d) return '';
  return `<p class="detail-checked">掲載情報の最終確認：${d}</p>`;
}

// ===== Spot Detail Page =====

(async function () {
  renderHeader('home');
  renderFooter();

  const container = document.getElementById('spotDetail');
  // spots/{id}.html が window.WANSAKA_SPOT_ID を書いている（旧 spot.html?id=xxx は転送だけで、この js を読まない）
  const spotId = window.WANSAKA_SPOT_ID;

  if (!spotId) {
    container.innerHTML = '<div class="empty-state"><p>スポットが指定されていません</p></div>';
    return;
  }

  // spots/{id}.html には住所・備考などが生HTMLで入っている。読み込みに失敗した時は、
  // それを消さずにそのまま残す（電波の悪い出先で本文が消えていた・2026-12-26）
  const showMessage = (text) => {
    // 地図とお気に入りのボタンは js が動いてから使える物なので、使えない時は場所ごと消す
    container.querySelectorAll('[data-wait]').forEach(el => el.remove());
    if (!container.querySelector('.spot-detail')) {
      container.innerHTML = '<div class="empty-state"><p>' + text + '</p></div>';
    }
  };

  try {
    const [spots, dangerData] = await Promise.all([
      loadJSON('../data/spots.json'),
      // 危険情報は補助の欄。取れない時は空にして先へ進む
      loadJSON('../data/dangers.json').catch(() => [])
    ]);
    const dangers = Array.isArray(dangerData) ? dangerData : [];
    const spot = spots.find(s => s.id === spotId);

    if (!spot) {
      showMessage('スポットが見つかりませんでした');
      return;
    }

    // SEO関連（title/description/canonical/OGP/JSON-LD）は generate_spot_pages.py で
    // 静的HTMLに埋め込み済みのため、JSでの動的更新は不要

    // パス解決は common.js の getBasePath() に統一（/spots/ 配下なら '../'）
    const imgBase = getBasePath();
    const spotLinkBase = imgBase + 'spots/';

    // Build info
    const visitedStamp = spot.visited ? `<img src="${imgBase}images/stamp-visited.png" alt="運営者が訪問済み" class="detail-visited-stamp">` : '';

    let parkingText = 'なし';
    if (spot.parking.available) {
      parkingText = spot.parking.free ? 'あり（無料）' : 'あり（有料）';
    }

    // 有料の項目が1つでもあれば料金の注記を出す（駐車場・入場料・ドッグラン）。
    // 料金は改定されるので、掲載値がいつ時点のものかを明示して公式へ誘導する。
    const parkingPaid = !!(spot.parking && spot.parking.available && spot.parking.free === false);
    const admissionPaid = !!(spot.admission && spot.admission.free === false);
    const dogRunPaid = !!(spot.dogRun && spot.dogRun.available && spot.dogRun.free === false);
    const hasPaidInfo = parkingPaid || admissionPaid || dogRunPaid;

    // 期限付きの情報（工事・イベント期間の運用など）。until を過ぎたものは表示しない。
    // データは消さずに残る＝確認がすり抜けた時に古い案内を出し続けないための保険。
    // 消すのは人が公式で確認してから（scripts/check_spot_expiry.py 参照）
    const nowLocal = new Date();
    const todayISO = new Date(nowLocal.getTime() - nowLocal.getTimezoneOffset() * 60000)
      .toISOString().slice(0, 10);
    const tempRaw = Array.isArray(spot.temporary)
      ? spot.temporary
      : (spot.temporary ? [spot.temporary] : []);
    const activeTemps = tempRaw.filter(t =>
      t && typeof t.note === 'string' && t.note
      && typeof t.until === 'string' && /^\d{4}-\d{2}-\d{2}$/.test(t.until)
      && t.until >= todayISO
    );
    // 末尾に「（YYYY年M月D日まで）」を付ける。ただし note がその日付を既に含む時は付けない。
    // 「10月1日から有料化」のような予告型は note に日付を書く必要があり、
    // 機械的に付けると同じ日付が二重に出る（2026-09-12 枚方東部公園で発生）
    const untilSuffix = (iso, note) => {
      const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso);
      if (!m) return '';
      const label = `${Number(m[1])}年${Number(m[2])}月${Number(m[3])}日`;
      const short = `${Number(m[2])}月${Number(m[3])}日`;
      return (note.includes(label) || note.includes(short)) ? '' : `（${label}まで）`;
    };

    let toiletText = 'なし';
    // available が null（有無そのものが未確認）のときは「なし」と断定しない
    if (spot.toilet.available === null || spot.toilet.available === undefined) {
      toiletText = '情報なし（要確認）';
    } else if (spot.toilet.available) {
      // western が null（洋式/和式が未確認）のときは断定せず「あり」とだけ表示する
      if (spot.toilet.western === null || spot.toilet.western === undefined) {
        toiletText = 'あり';
      } else {
        toiletText = spot.toilet.western ? 'あり（洋式）' : 'あり（和式）';
      }
    }

    let dogRunText = 'なし';
    if (spot.dogRun.available) {
      dogRunText = spot.dogRun.free ? 'あり（無料）' : 'あり（有料）';
      if (spot.dogRun.detail) dogRunText += ` / ${escapeHtml(spot.dogRun.detail)}`;
    }

    // 入場自体は無料でも fee に駐車場代・一部有料施設などの補足がある場合は捨てずに表示する。
    // fee が既に「無料」を含む場合はそのまま（「無料（〜は無料（〜））」の二重表記を防ぐ）
    const admissionFee = (spot.admission.fee || '').trim();
    let admissionText;
    if (spot.admission.free) {
      if (!admissionFee) {
        admissionText = '無料';
      } else {
        admissionText = admissionFee.includes('無料')
          ? escapeHtml(admissionFee)
          : `無料（${escapeHtml(admissionFee)}）`;
      }
    } else {
      admissionText = `有料（${escapeHtml(admissionFee)}）`;
    }

    // 公式URLは http(s) のみ許可（javascript: 等のスキーム混入を防ぐ）
    const officialUrlSafe = /^https?:\/\//i.test(spot.officialUrl || '') ? spot.officialUrl : '';

    // 地図は必ず座標で指定する。以前は名称+住所の文字列検索だったが、
    // Googleが場所を特定できないと地図が表示されない（水越川で発生）。
    // parking.lat/lng があれば駐車場を指す。無ければスポットの座標。
    const pk = spot.parking || {};
    const hasParkingPin = typeof pk.lat === 'number' && typeof pk.lng === 'number';
    const mapLat = hasParkingPin ? pk.lat : spot.lat;
    const mapLng = hasParkingPin ? pk.lng : spot.lng;
    const hasCoords = typeof mapLat === 'number' && typeof mapLng === 'number';
    const mapCoord = hasCoords ? encodeURIComponent(mapLat + ',' + mapLng) : '';

    const isFav = isFavorite(spot.id);

    // Build gallery
    const rawImages = spot.images || (spot.imageUrl ? [spot.imageUrl] : []);
    const images = rawImages.map(img => imgBase + img);
    // 写真の説明文（2026-10-13）。captions は images と同じ並びの文字列の配列（空文字は説明なし）。
    // 画像の alt にも使う。generate_spot_pages.py の同じ処理と揃えること
    const captions = Array.isArray(spot.captions) ? spot.captions : [];
    const capOf = i => (typeof captions[i] === 'string' ? captions[i].trim() : '');
    // 小さい写真が無い時は、onerror で元の写真に替える。
    // 見出しの小さい写真。generate_spot_pages.py が images/spots/{フォルダ}/thumb/ に作る
    const thumbOf = img => img.replace(/([^/]+)$/, 'thumb/$1');
    let galleryHtml = '';
    if (images.length > 0) {
      galleryHtml = `
        <div class="spot-gallery">
          <div class="spot-gallery-main">
            <img src="${escapeHtml(images[0])}" alt="${escapeHtml(capOf(0) || spot.name)}" class="spot-gallery-img" id="galleryMainImg" width="1200" height="900">
            ${images.length > 1 ? `
              <button class="gallery-nav gallery-prev" id="galleryPrev" aria-label="前の写真"><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 5l-7 7 7 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
              <button class="gallery-nav gallery-next" id="galleryNext" aria-label="次の写真"><svg width="18" height="18" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
            ` : ''}
          </div>
          ${captions.length ? `<p class="spot-gallery-caption" id="galleryCaption">${escapeHtml(capOf(0))}</p>` : ''}
          ${images.length > 1 ? `
            <div class="spot-gallery-thumbs">
              ${images.map((img, i) => `<button type="button" class="spot-gallery-pick" data-index="${i}" aria-label="${i + 1}枚目の写真を見る"${i === 0 ? ' aria-current="true"' : ''}><img src="${escapeHtml(thumbOf(img))}" onerror="this.onerror=null;this.src=this.src.replace('/thumb/','/')" alt="" width="72" height="54" class="spot-gallery-thumb${i === 0 ? ' active' : ''}"></button>`).join('')}
            </div>
          ` : ''}
        </div>
      `;
    }

    container.className = '';
    container.innerHTML = `
      <div class="spot-detail">
        ${galleryHtml}
        <div class="spot-detail-header">
          ${visitedStamp}
          <h1 class="spot-detail-title">${escapeHtml(spot.name)}</h1>
        </div>
        <p class="spot-detail-address">${escapeHtml(spot.address)}</p>
        <button type="button" class="detail-fav-btn${isFav ? ' active' : ''}" id="detailFavBtn" aria-pressed="${isFav}">
          ${HEART_ICON}<span>${isFav ? 'お気に入り済み' : 'お気に入りに追加'}</span>
        </button>

        ${hasCoords ? `
        <iframe
          class="spot-map"
          title="${escapeHtml(spot.name)}の地図"
          src="https://maps.google.co.jp/maps?q=${mapCoord}&output=embed&z=${hasParkingPin ? 17 : 16}"
          allowfullscreen
          loading="lazy"
          referrerpolicy="no-referrer-when-downgrade"
        ></iframe>
        <p class="spot-map-note">
          <span>${hasParkingPin ? '地図のピンは駐車場の位置' : '地図のピンはスポットのおおよその位置'}</span>
          <a class="spot-map-link" href="https://www.google.com/maps/search/?api=1&query=${mapCoord}" target="_blank" rel="noopener">Googleマップで開く</a>
        </p>
        ` : ''}

        <div class="detail-info-list">
          <div class="detail-info-item">
            <span class="detail-info-label">駐車場</span>
            <span class="detail-info-value">${parkingText}</span>
          </div>
          <div class="detail-info-item">
            <span class="detail-info-label">トイレ</span>
            <span class="detail-info-value">${toiletText}</span>
          </div>
          <div class="detail-info-item">
            <span class="detail-info-label">ドッグラン</span>
            <span class="detail-info-value">${dogRunText}</span>
          </div>
          <div class="detail-info-item">
            <span class="detail-info-label">入場料</span>
            <span class="detail-info-value">${admissionText}</span>
          </div>
          ${officialUrlSafe ? `
          <div class="detail-info-item">
            <span class="detail-info-label">公式HP</span>
            <span class="detail-info-value"><a href="${escapeHtml(officialUrlSafe)}" target="_blank" rel="noopener noreferrer">${escapeHtml(officialUrlSafe.replace(/^https?:\/\//, '').replace(/\/$/, ''))}</a></span>
          </div>` : ''}
        </div>

        ${hasPaidInfo ? `
          <p class="detail-fee-note">掲載時点の料金です。最新の料金は公式サイトでご確認ください。</p>
        ` : ''}

        ${activeTemps.length ? `
          <div class="detail-temp">
            ${activeTemps.map(t => `<p class="detail-temp-note">${escapeHtml(t.note)}${untilSuffix(t.until, t.note)}</p>`).join('')}
          </div>
        ` : ''}

        ${dogSizeWarnings(spot).map(w => `<div class="detail-warn">${escapeHtml(w)}</div>`).join('')}

        ${spot.remarks ? `
          <div class="detail-remarks">
            <h3>備考・犬連れでのポイント</h3>
            <p>${(() => {
              const sentences = escapeHtml(spot.remarks).split('。').filter(s => s);
              let html = '';
              let buffer = '';
              for (let i = 0; i < sentences.length; i++) {
                const s = sentences[i] + '。';
                buffer += s;
                if (buffer.length >= 30 || i === sentences.length - 1) {
                  html += buffer + (i < sentences.length - 1 ? '<br>' : '');
                  buffer = '';
                }
              }
              return html;
            })()}</p>
          </div>
        ` : ''}

        ${visitMemoHtml(spot)}
        ${lastCheckedHtml(spot)}

        <div class="share-buttons">
          <span class="share-label">シェア</span>
          <a href="https://twitter.com/intent/tweet?text=${encodeURIComponent(spot.name + ' - わんさかんさい')}&url=${encodeURIComponent(window.location.href)}" target="_blank" rel="noopener noreferrer" class="share-btn share-x">X</a>
          <a href="https://social-plugins.line.me/lineit/share?url=${encodeURIComponent(window.location.href)}" target="_blank" rel="noopener noreferrer" class="share-btn share-line">LINE</a>
          <a href="https://www.facebook.com/sharer/sharer.php?u=${encodeURIComponent(window.location.href)}" target="_blank" rel="noopener noreferrer" class="share-btn share-fb">Facebook</a>
        </div>

        ${(() => {
          const related = dangers.filter(d => {
            const text = d.location + d.description;
            return spotNameMatchesText(spot, text, spots);
          });
          if (related.length === 0) return '';
          related.sort((a, b) => new Date(b.date) - new Date(a.date));
          return `
            <div class="detail-danger-alert">
              <h3>このスポットに関する危険情報</h3>
              ${related.map(d => `
                <div class="detail-danger-item">
                  <span class="danger-card-type">${escapeHtml(d.type)}</span>
                  <span class="detail-danger-date">${escapeHtml(d.date)}</span>
                  <p>${escapeHtml(d.summary || d.description)}</p>
                  ${d.summary ? `<details class="danger-detail"><summary><span class="when-closed">詳しく見る</span><span class="when-open">閉じる</span></summary>${paragraphize(d.description)}</details>` : ''}
                </div>
              `).join('')}
            </div>
            <a href="${getBasePath()}danger.html" class="detail-danger-more">危険情報の一覧を見る</a>
          `;
        })()}
      </div>
    `;
    // Gallery controls
    if (images.length > 1) {
      let currentIndex = 0;
      const mainImg = document.getElementById('galleryMainImg');
      const thumbs = container.querySelectorAll('.spot-gallery-thumb');
      const picks = container.querySelectorAll('.spot-gallery-pick');
      const strip = container.querySelector('.spot-gallery-thumbs');
      const prevBtn = document.getElementById('galleryPrev');
      const nextBtn = document.getElementById('galleryNext');

      const capEl = document.getElementById('galleryCaption');
      function showImage(index) {
        currentIndex = index;
        mainImg.src = images[index];
        mainImg.alt = capOf(index) || spot.name;
        if (capEl) capEl.textContent = capOf(index);
        thumbs.forEach((t, i) => t.classList.toggle('active', i === index));
        picks.forEach((p, i) => { if (i === index) p.setAttribute('aria-current', 'true'); else p.removeAttribute('aria-current'); });
        // 選んだ写真が列の外にある時は、列だけを横に送る（ページは動かさない）
        const p = picks[index];
        const left = p.offsetLeft - strip.offsetLeft;
        if (left < strip.scrollLeft) strip.scrollLeft = left;
        else if (left + p.offsetWidth > strip.scrollLeft + strip.clientWidth) strip.scrollLeft = left + p.offsetWidth - strip.clientWidth;
      }

      prevBtn.addEventListener('click', () => showImage((currentIndex - 1 + images.length) % images.length));
      nextBtn.addEventListener('click', () => showImage((currentIndex + 1) % images.length));
      picks.forEach(p => p.addEventListener('click', () => showImage(Number(p.dataset.index))));

      // スワイプでも写真を切り替える（2026-11-25・運営者の依頼）。
      // 指1本で横に40px以上、かつ縦の動きより十分大きく動いた時だけ切り替える。
      // 縦のスクロールやピンチ拡大は邪魔しない（preventDefault しない・2本指は数えない）。
      const swipeArea = mainImg.closest('.spot-gallery-main');
      let sx = null, sy = null, decided = false;
      swipeArea.addEventListener('touchstart', e => {
        if (e.touches.length !== 1 || e.target.closest('.gallery-nav')) { sx = null; return; }
        sx = e.touches[0].clientX;
        sy = e.touches[0].clientY;
        decided = false;
      }, { passive: true });
      swipeArea.addEventListener('touchmove', e => {
        if (sx === null) return;
        if (e.touches.length !== 1) { sx = null; return; }
        if (decided) return;
        // 動き始め（合計16px）の向きで一度だけ決める。縦が勝っていればスクロールとみなして追わない。
        // 横で決まったら、途中で少し縦にぶれても追い続ける（最後の判定は touchend で行う）
        const mx = Math.abs(e.touches[0].clientX - sx);
        const my = Math.abs(e.touches[0].clientY - sy);
        if (mx + my < 16) return;
        decided = true;
        if (my > mx) sx = null;
      }, { passive: true });
      // 写真の外に2本目の指を置いた時も追うのをやめる（ピンチなど）
      document.addEventListener('touchstart', e => {
        if (sx !== null && e.touches.length > 1) sx = null;
      }, { passive: true, capture: true });
      swipeArea.addEventListener('touchcancel', () => { sx = null; }, { passive: true });
      swipeArea.addEventListener('touchend', e => {
        if (sx === null || e.changedTouches.length !== 1) { sx = null; return; }
        const dx = e.changedTouches[0].clientX - sx;
        const dy = e.changedTouches[0].clientY - sy;
        sx = null;
        if (Math.abs(dx) < 40 || Math.abs(dx) < Math.abs(dy) * 1.5) return;
        const n = images.length;
        showImage(dx < 0 ? (currentIndex + 1) % n : (currentIndex - 1 + n) % n);
      }, { passive: true });
    }

    // Favorite button
    const favBtn = document.getElementById('detailFavBtn');
    favBtn.addEventListener('click', () => {
      const isNow = toggleFavorite(spot.id);
      favBtn.innerHTML = `${HEART_ICON}<span>${isNow ? 'お気に入り済み' : 'お気に入りに追加'}</span>`;
      favBtn.classList.toggle('active', isNow);
      favBtn.setAttribute('aria-pressed', isNow);
    });

    // Nearby spots
    const nearby = spots
      .filter(s => s.id !== spot.id)
      .map(s => ({ ...s, _distance: calcDistance(spot.lat, spot.lng, s.lat, s.lng) }))
      .sort((a, b) => a._distance - b._distance)
      .slice(0, 6);   // 件数は generate_spot_pages.py の NEARBY_COUNT と同じにする

    if (nearby.length > 0) {
      const nearbyEl = document.createElement('div');
      nearbyEl.className = 'nearby-spots';
      nearbyEl.innerHTML = `
        <h3>近くのスポット</h3>
        ${nearby.map(s => `
          <a href="${spotLinkBase}${encodeURIComponent(s.id)}.html" class="nearby-spot-card">
            <span class="nearby-spot-name">${escapeHtml(s.name)}</span>
            <span class="nearby-spot-dist">${formatDistance(s._distance)}</span>
          </a>
        `).join('')}
      `;
      container.querySelector('.spot-detail').appendChild(nearbyEl);
    }

    // このスポットに行ったブログ記事（2026-09-25）。generate_spot_pages.py が #spotDetail の外に
    // 生HTMLで置いている（クローラーにリンクを残すため）。表示では「近くのスポット」の手前へ移す
    const blogsEl = document.getElementById('spotBlogs');
    if (blogsEl) {
      const detailEl = container.querySelector('.spot-detail');
      const nearbyNode = detailEl.querySelector('.nearby-spots');
      if (nearbyNode) {
        detailEl.insertBefore(blogsEl, nearbyNode);
      } else {
        detailEl.appendChild(blogsEl);
      }
    }

    // 楽天 + じゃらん アフィリエイト（ペット可宿）
    // 2026-09-10: 配置を最下部から「備考の直後」へ移し、出す物を3段にした。
    //   ①rakutenHotelId … その宿泊施設そのもの（楽天の施設ページへ直リンク）
    //   ②stayKeyword    … 近隣の地名で「ペットと泊まれる宿」を検索（白浜・長浜・琵琶湖など）
    //   ③どちらも無い   … 宿ではなく「持っていくもの」の物販枠（下の goodsMode）
    // 変えた理由: GA4で affiliate_click が7日で2件（PVの0.27%）。最下部に県別リンクでは
    // 「このスポットに行く人」の関心と繋がらず、押す理由が無かった。
    (() => {
      // スポットの都道府県を判定（app.jsのgetPrefectureと同一ロジック）
      const prefMatch = (spot.address || '').match(/^(北海道|東京都|京都府|大阪府|.+?県)/);
      const prefName = prefMatch ? prefMatch[1] : '';
      // 楽天トラベルのキーワード検索は f_query が Shift_JIS（UTF-8で渡すと文字化けして0件になる）。
      // JSにエンコーダが無いので、採用した地名だけ表で持つ。
      // ★0件になる地名は入れないこと。採用前に必ず件数を確かめる（2026-09-10時点:
      //   白浜24件・和歌山42件・長浜6件・琵琶湖14件・丹波21件。高槻1件・寝屋川0件は不採用）
      const STAY_KW_SJIS = {
        '白浜': '%94%92%95l', '和歌山': '%98a%89%CC%8ER', '長浜': '%92%B7%95l',
        '琵琶湖': '%94%FA%94i%8C%CE', '丹波': '%92O%94g',
      };
      const hotelId = (typeof spot.rakutenHotelId === 'string' && /^\d+$/.test(spot.rakutenHotelId))
        ? spot.rakutenHotelId : '';
      // じゃらんの施設ID（jalan.net/yad{ID}/）。A8の自由URL（a8ejpredirect）で施設ページへ直リンクできる
      //（2026-09-10に実際に踏み、指定先へA8の計測パラメータ付きで着地することを確認済み）
      const jalanYadId = (typeof spot.jalanYadId === 'string' && /^\d+$/.test(spot.jalanYadId))
        ? spot.jalanYadId : '';
      const kw = (spot.stayKeyword && STAY_KW_SJIS[spot.stayKeyword]) ? spot.stayKeyword : '';

      let travelUrl = '', headingText = '', rakutenLabel = '', affKind = '';
      if (hotelId) {
        travelUrl = `https://travel.rakuten.co.jp/HOTEL/${hotelId}/${hotelId}.html`;
        // じゃらんにも施設ページがあれば2社並べるので、見出しから社名を外す
        headingText = jalanYadId ? 'この宿の空室と料金を見る' : 'この宿の空室と料金を楽天トラベルで見る';
        rakutenLabel = jalanYadId ? '楽天トラベルで見る' : '空室・料金を見る';
        affKind = 'rakuten-hotel';
      } else if (kw) {
        travelUrl = `https://kw.travel.rakuten.co.jp/keyword/Event.do?f_query=${STAY_KW_SJIS[kw]}&f_category=3&f_area=9&f_max=30&f_su=2&f_sort=0`;
        headingText = `${kw}で愛犬と泊まれる宿を探す`;
        rakutenLabel = '楽天トラベルで探す';
        affKind = 'rakuten-kw';
      }
      // 楽天アフィリの「どこでもリンク」形式（既存IDを流用、link_typeはtextのまま＝規約上安全）
      const RAKUTEN_AFFILIATE_ID = '535b3809.5ed3e82b.535b380a.3e77d4ae';
      const rakutenLink = `https://hb.afl.rakuten.co.jp/hgc/${RAKUTEN_AFFILIATE_ID}/?pc=${encodeURIComponent(travelUrl)}&link_type=text`;
      // じゃらんnet（A8.net 経由）。施設IDがあれば a8ejpredirect で施設ページへ直リンク、
      // 無ければ汎用リンク。楽天が施設直リンクなのにじゃらんが汎用だと文脈が合わないので、
      // その組み合わせの時だけじゃらんを出さない
      const JALAN_A8MAT = '4B3G6J+9ICAE2+14CS+64JTE';
      const jalanLink = jalanYadId
        ? `https://px.a8.net/svt/ejp?a8mat=${JALAN_A8MAT}&a8ejpredirect=${encodeURIComponent(`https://www.jalan.net/yad${jalanYadId}/`)}`
        : `https://px.a8.net/svt/ejp?a8mat=${JALAN_A8MAT}`;
      const jalanTracker = `https://www13.a8.net/0.gif?a8mat=${JALAN_A8MAT}`;
      const jalanLabel = jalanYadId ? 'じゃらんで見る' : 'じゃらんnetで探す';
      const jalanKind = jalanYadId ? 'jalan-hotel' : 'jalan';
      const showJalan = !hotelId || !!jalanYadId;

      const affEl = document.createElement('div');
      // affiliate-inline = 本文の途中に置く時の枠付きスタイル（ブログ記事と共通）
      affEl.className = 'affiliate-stay affiliate-inline';
      // 「泊まる」文脈が薄いスポット（宿の施設IDも近隣地名も無い）では、
      // 宿リンクの代わりに「持っていくもの」の物販枠を出す（2026-09-10）。
      // 以前の県別の宿リンクはGA4実測でほぼ押されておらず（7日で2件・PVの0.27%）、
      // 日帰りの公園を見ている人には、出かける前に要る物の方が文脈が合う。
      const goodsMode = !hotelId && !kw;
      if (goodsMode) {
        affEl.classList.add('affiliate-goods');
        // 商品は2026-09-10に楽天の商品ページを開いて販売中を確認したもの。価格は変わるので書かない。
        // 犬種を選ばない定番3点に絞る（点数を増やすほど選べなくなる）
        const GOODS = [
          { name: 'リッチェル お散歩ハンディシャワー', note: '給水とおしっこの洗い流しが1本で済む',
            url: 'https://item.rakuten.co.jp/d-fit/70437/' },
          { name: 'ライオン ペットキレイ 除菌できるウェットティッシュ', note: '足ふきに。ノンアルコール・無香料',
            url: 'https://item.rakuten.co.jp/chanet/67510/' },
          { name: 'BOS うんちが臭わない袋 ペット用', note: 'うんちの臭いを閉じ込める袋。帰りの車内が助かる',
            url: 'https://item.rakuten.co.jp/rcmdse/lp-4560224462757/' },
        ];
        // そのスポットで要る物を先に出す（2026-11-02）。spot.gear（manner / carry）は公式で「必須」と
        // 確かめたスポットにだけ付く（check_spot_data.py NG16）。water タグは水遊びができる場所。
        // サイズや男女で選ぶ物なので、1商品に固定せず楽天の検索結果へつなぐ（売り切れ・終売で切れない）
        const GEAR_GOODS = {
          manner: [
            { name: '犬用マナーウェア', note: 'このスポットはマナーウェアが要る場所がある。男の子用・女の子用とサイズで選ぶ', kw: 'マナーウェア 犬' },
          ],
          carry: [
            { name: 'ペットカート', note: 'このスポットはカートかキャリーが要る場所がある', kw: 'ペットカート' },
            { name: '犬用キャリーバッグ', note: '顔まで隠れるタイプでないと入れない場所もある', kw: '犬 キャリーバッグ' },
          ],
          water: [
            { name: '犬用ライフジャケット', note: '川や海で泳がせる時に', kw: '犬 ライフジャケット' },
            { name: '犬用の吸水タオル', note: '水遊びのあと、車に乗る前に', kw: '犬 吸水タオル' },
          ],
        };
        const gear = Array.isArray(spot.gear) ? spot.gear.filter(g => g === 'manner' || g === 'carry') : [];
        if (Array.isArray(spot.tags) && spot.tags.includes('water')) gear.push('water');
        // 条件ごとの1つ目を先に並べ、次に2つ目、足りなければ定番で埋めて3点にする
        const picked = [];
        for (let i = 0; i < 2; i++) {
          gear.forEach(g => { const it = GEAR_GOODS[g][i]; if (it) picked.push({ ...it, kind: 'rakuten-gear' }); });
        }
        const items = picked.concat(GOODS.map(g => ({ ...g, kind: 'rakuten-item' }))).slice(0, 3);
        const goodsLink = (u) => `https://hb.afl.rakuten.co.jp/hgc/${RAKUTEN_AFFILIATE_ID}/?pc=${encodeURIComponent(u)}&link_type=text`;
        const itemUrl = (g) => g.url || `https://search.rakuten.co.jp/search/mall/${encodeURIComponent(g.kw)}/`;
        affEl.innerHTML = `
        <div class="affiliate-stay-head">
          <span class="affiliate-pr-tag">PR</span>
          <span class="affiliate-stay-text">犬とのお出かけに持っていくもの</span>
        </div>
        <ul class="affiliate-goods-list">
          ${items.map(g => `<li><a href="${goodsLink(itemUrl(g))}" target="_blank" rel="sponsored noopener" class="affiliate-btn affiliate-goods-link" data-aff="${g.kind}" data-aff-pref="${escapeHtml(prefName || 'unknown')}" data-aff-page="spot:${escapeHtml(spot.id)}">${escapeHtml(g.name)}<span class="affiliate-goods-note">${escapeHtml(g.note)}</span></a></li>`).join('')}
        </ul>
        <p class="affiliate-goods-foot">楽天市場の${picked.length ? '商品ページ・検索結果' : '商品ページ'}が開きます</p>
      `;
      } else {
      affEl.innerHTML = `
        <div class="affiliate-stay-head">
          <span class="affiliate-pr-tag">PR</span>
          <span class="affiliate-stay-text">${headingText}</span>
        </div>
        <div class="affiliate-btns${showJalan ? '' : ' affiliate-btns-single'}">
          <a href="${rakutenLink}" target="_blank" rel="sponsored noopener" class="affiliate-btn affiliate-btn-rakuten" data-aff="${affKind}" data-aff-pref="${escapeHtml(prefName || 'unknown')}" data-aff-page="spot:${escapeHtml(spot.id)}">${rakutenLabel}</a>
          ${showJalan ? `<a href="${jalanLink}" target="_blank" rel="sponsored nofollow noopener" class="affiliate-btn affiliate-btn-jalan" data-aff="${jalanKind}" data-aff-pref="${escapeHtml(prefName || 'unknown')}" data-aff-page="spot:${escapeHtml(spot.id)}">${jalanLabel}</a>` : ''}
        </div>
        ${showJalan ? `<img border="0" width="1" height="1" src="${jalanTracker}" alt="" style="display:none;">` : ''}
      `;
      }
      // 備考（読み終えた直後）に置く。訪問メモ・最終確認日があればその後ろ（2026-10-10。
      // 運営者のメモを広告の下に埋もれさせない）。備考が無いスポットは従来どおり末尾
      const remarksEl = container.querySelector('.detail-checked') || container.querySelector('.detail-visit') || container.querySelector('.detail-remarks');
      if (remarksEl) {
        remarksEl.insertAdjacentElement('afterend', affEl);
      } else {
        container.querySelector('.spot-detail').appendChild(affEl);
      }

      // GAのクリック計測は js/common.js の委譲リスナーが拾う（data-aff / data-aff-pref /
      // data-aff-page を見ている）。ここでバインドすると二重計測になるので書かないこと。
    })();

  } catch (e) {
    console.error(e);
    showMessage('データの読み込みに失敗しました');
  }
})();
