// ===== Favorites Page =====

(async function () {
  renderHeader('favorites');
  renderFooter();

  const container = document.getElementById('spotList');
  const countEl = document.getElementById('spotCount');
  const favIds = getFavorites();

  // 詳細でハートを押してから戻った時（ブラウザがページを残していた時）に、古い一覧のままにしない
  const favKey = () => [...getFavorites()].sort().join(',');
  let shownKey = favKey();
  window.addEventListener('pageshow', (e) => {
    if (e.persisted && favKey() !== shownKey) location.reload();
  });

  if (favIds.size === 0) {
    countEl.textContent = '';
    container.innerHTML = `
      <div class="empty-state">
        <img src="images/chihuahua-notfound.png" alt="" class="empty-state-img">
        <p>まだお気に入りはありません</p>
        <p style="margin-top:8px;font-size:0.85rem;"><a href="index.html">スポット一覧</a>でハートを押して追加しましょう</p>
      </div>
    `;
    return;
  }

  let spots;
  try {
    spots = await loadJSON('data/spots.json');
  } catch (e) {
    console.error(e);
    container.innerHTML = '<div class="empty-state"><p>お気に入りを読み込めませんでした。登録は消えていません。電波の良い所で開き直すか、<a href="spots/index.html">全スポット一覧</a>をご覧ください。</p></div>';
    return;
  }

  function renderFavList() {
    const current = getFavorites();
    shownKey = favKey();
    const list = spots.filter(s => current.has(s.id));

    if (list.length === 0) {
      countEl.textContent = '';
      container.innerHTML = `
        <div class="empty-state">
          <img src="images/chihuahua-notfound.png" alt="" class="empty-state-img">
          <p>お気に入りが空になりました</p>
          <p style="margin-top:8px;font-size:0.85rem;"><a href="index.html">スポット一覧に戻る</a></p>
        </div>
      `;
      return;
    }

    countEl.innerHTML = `<b>${list.length}</b>件`;

    // 一覧1件の形はトップと同じ（common.js の spotRowHTML）
    container.innerHTML = list.map(s => spotRowHTML(s)).join('');
  }

  renderFavList();

  // ハートを押すとリストから除去
  container.addEventListener('click', (e) => {
    const favBtn = e.target.closest('.fav-btn');
    if (!favBtn) return;
    e.preventDefault();
    const at = [...container.querySelectorAll('.fav-btn')].indexOf(favBtn);
    toggleFavorite(favBtn.dataset.id);
    renderFavList();
    // 外した行は消えるので、次の行のハートへキーボードの位置を移す
    const rest = container.querySelectorAll('.fav-btn');
    const next = rest[Math.min(at, rest.length - 1)] || container.querySelector('a');
    if (next) next.focus({ preventScroll: true });
  });
})();
