# X（Twitter）自動投稿の実装詳細

わんさかんさい（@wansakansai）のX自動投稿の詳細実装メモ。CLAUDE.mdから分離。

---

## 危険情報のX自動投稿（@wansakansai）

- 危険情報に変更があった場合、追加・更新エントリを自動でXにポスト（削除はポストしない）
- タスク内の STEP 6.5 で実行。`scripts/post_danger_to_x.py` が差分検出 + Cookieリフレッシュ + 投稿を担当
- **更新の投稿は、その項目の前回の投稿と文面が同じなら出さない**（2026-12-25・運営者決定。毎日追記されるクマの項目で、同じ投稿が3日続いたため）。判定は post_danger_to_x.py の split_same_text、比べる相手は x_post_history.json の text_full。「追加」は必ず投稿する。見送った分は出力に「前回と同じ文面のため投稿しない」と出て、結果ファイルの skipped_same_text に入る
- 差分検出は `scripts/dangers_prev.json`（前回スナップショット、.gitignore）と現在の dangers.json を比較
- 投稿ライブラリ: `C:/Users/imao_/.claude/x_poster.py`（汎用、Playwright使用）
- 投稿本文は「入口」位置づけで最低限（場所・種別）+ サイト誘導URL + ハッシュタグ4個（#わんさかんさい #犬のいる暮らし #{県}わんこ #犬の安全）。種別に「毒餌」が入る時だけ #毒餌注意 を足す
- 都道府県タグはlocationから自動判定（大阪/兵庫/京都/奈良/滋賀/和歌山、該当なしは「関西」）
- 文字数カウントはX内部仕様（日本語1文字=2、URL=23固定）で計算。280ウェイト上限（=日本語実質140文字）
- 送信は投稿画面の「ポスト」ボタンを押す。Ctrl+Enter は使わない＝二重投稿を避ける（画面の部品の探し方は x_poster.py が正本。2026-12-20 にXの画面が作り直された）
- **★ボタンの位置が止まってから押す（2026-12-31）★** 本文にリンクがあると、打ち終えて0.6〜1.3秒後にリンクの画像が出てボタンが約300px下へ動く。1秒待って押すと当たらず「投稿画面が閉じない」で失敗した（12/30 ロクハ公園）。空振りした時は「ボタンに当たっていない」と「本文を運ぶ通信が無い」の両方を確かめた場合だけ、最大3回まで押す。どちらかでも怪しければ押し直さず失敗にする。**押し方を変えたら `python scripts/test_x_poster_send.py`**（偽の画面で試す・本物のXへはつながない）。**入力欄は新しい形（textarea）と前の形（contenteditable の div）の両方を探す**（2027-01-01。うちどころのアカウントで前の形に戻っていて2件失敗した。うちどころのセッションが部品を直し、こちらの試験に名前が old_ で始まる前の形の場面を足した）
- 複数件の場合は1件ずつ分割投稿（間隔30〜120秒のランダム）
- 投稿失敗してもタスクは続行（メール本文に失敗内容+投稿本文を記載、ユーザーが手動フォロー）
- 投稿結果は `scripts/x_post_result.json` に保存され、メール通知で本文確認可能

## X自動投稿 拡張（スポット・ブログ・週次・季節）

危険情報以外にもX自動投稿の導線を追加している。共通ヘルパーは `scripts/x_auto_helpers.py`（季節ウィンドウ判定、気象庁API天気取得、投稿履歴管理、文面バリエーション生成）。投稿履歴は `scripts/x_post_history.json`（.gitignore、重複回避用）。

**全機能共通の原則:**
- **嘘を流さない**: 桜/紅葉/水遊びは季節ウィンドウ内のみ季節フレーズ挿入（SEASONAL_WINDOWSで保守的に定義）。天気は気象庁APIで確認済みのみ言及。施設情報はspots.jsonの事実のみ使用
- **Bot感をなくす**: 各スクリプトでランダム遅延、文面テンプレートを複数用意してランダム選択、絵文字は最小限
- **★起動し直さない（2026-09-09追加）★**: どのスクリプトも投稿前にランダム遅延を挟むため、Bashツールのバックグラウンド実行が10分あたりで「打ち切られた」ように見えることがある。**プロセスは生きているので起動し直さないこと**。1本目と2本目が両方とも投稿に進んで二重投稿になりうる。状態は各スクリプトのstdoutログ（`Posting jitter:` / `[post jitter]` の行に、あと何分待つかが出ている）と `tasklist` のpythonの有無で確認する。2026-09-09に危険情報タスクで実際に起動し直しが行われた（遅延14分24秒・結果的に二重投稿は起きなかったが偶然）。プロセスが生きている根拠は2つ。①2026-09-09に13分20秒のスリープをバックグラウンドで走らせ、13分21秒後に完走することを直接実測した ②daily-spotが31分・44分・58分の遅延後も同じ起動方法で投稿に成功している

**各機能:**

1. **今日のおすすめ** - `scripts/post_daily_spot.py`
   - スケジュール: 毎日19:00 JST（スクリプト内で0〜60分遅延 → 実投稿19:00〜20:10）
   - タスクID: `wansakansai-daily-spot`
   - 選出ロジック（2026-09-25改定・運営者の依頼「需要のありそうなところを中心に、でも同じ場所ばかりにしない」）:
     点数 = 間隔の係数 × (1 + 需要 + 写真3.0 + 訪問済み0.5 + 旬の季節タグ3.0 + ドッグラン0.3 + 入場無料0.2) × 府県の散らし、の重み付きランダム
     - 需要: Search Console のページ別表示回数（直近90日）を `2.0 × log10(1 + 表示/50)`、上限4.0。元データは `Documents/wansakansai/spot_demand.json`（ローカルのみ・週次SEOタスクがSTEP 1の7で毎週更新・`scripts/update_spot_demand.py`）
     - 写真: 写真があるとXのリンクカードにその写真が出る（無いとロゴ）
     - 間隔（掛け算）: 30日以内は出さない／30〜59日×0.25／60〜89日×0.5／90日以上×0.75／未投稿×1
     - 府県の散らし: 直前の投稿（おすすめ・新スポット）と同じ府県は×0.6
     - `stay-only` は除外。季節タグだけで季節外のスポットは、表示300回以上か写真ありの時だけ出す（文面は季節外なら季節の言葉を入れない）
     - 90日の試算（8回平均）: 表示300回以上か写真ありが約7割、表示50回未満が約2.5割、違うスポット約87/90、同じスポットは最多2回。`python scripts/post_daily_spot.py --simulate 90` で確かめられる（投稿も履歴の書き換えもしない）

2. **新規スポット追加時** - `scripts/post_new_spot.py <spot_id>`
   - **ふだんは手で呼ばない**。`merge_new_spots.py --apply` が順番待ち（`scripts/new_spot_queue.json`）に足し、daily-spot タスクの `post_next_new_spot.py` が今日のおすすめの代わりに1日1件出す。手で呼ぶのは急ぐ時だけ
   - 「【新スポット追加】」プレフィックスで既存の daily post と見分ける
   - 投稿前遅延は短め（5〜20分）

3. **新規ブログ記事公開時** - `scripts/post_new_blog.py <slug>`
   - ブログ記事追加作業の最後に手動/自動で呼び出す
   - `blog/<slug>.html` のメタ情報（og:title, description）を自動抽出
   - 「【ブログ更新】」プレフィックス

4. **週次まとめ** - `scripts/post_weekly_digest.py` … **2026-09-08に廃止（稼働していない）**
   - 廃止理由: GA4でX経由の流入が28日間で24セッション（全体の0.7%）・平均滞在3秒と実測され、続ける根拠が無かった
   - スクリプト・タスク定義のアーカイブと復活手順: `Claude_backup/自動タスク/_廃止アーカイブ_weekly-digest_2026-09-08/`
   - 廃止前の仕様: 毎週土曜20:00 JST・タスクID `wansakansai-weekly-digest`・`git log --diff-filter=A --since="7 days ago"` で新規追加ファイルを検出＋90日以上未投稿スポットのピックアップ

5. **季節特集** - `scripts/post_seasonal_feature.py <tag>` （手動トリガー）
   - 季節の変わり目（桜開花、紅葉スタート、梅雨入りなど）に手動で実行
   - 対応タグ: `sakura`, `koyo`, `water`, `rain`
   - 該当タグのスポットを最大5件まとめて1投稿
   - オフシーズン実行は `--force` で明示する必要あり（安全装置）

**メール通知:**
- `send_notify.py wansakansai-daily` サブコマンドで daily/weekly/seasonal 全共通（投稿結果JSON `scripts/x_post_result.json` を渡す）
- 危険情報は従来通り `wansakansai` サブコマンド

## X認証（Cookie自動リフレッシュ）

- 専用プロファイルのChromeを **タスク実行時だけ headless で一時起動** し、CDP経由でCookieを借りる方式
- 通常時はChromeは動いていない（普段のブラウザ利用を邪魔しない）
- 専用プロファイル: `C:/Users/imao_/.claude/x_chrome_profile_wansakansai`（普段のChromeと完全分離）
- Chrome起動フラグ: `--remote-debugging-port=9222 --remote-allow-origins=* --user-data-dir=C:\Users\imao_\.claude\x_chrome_profile_wansakansai --headless=new`
  - Chrome 136+ のセキュリティ強化で、デフォルトプロファイルではdebug portが無効化されるため専用プロファイル必須
- リフレッシュスクリプト: `C:/Users/imao_/.claude/refresh_x_cookies.py`
  - `--auto` オプションでChromeの起動・終了も自動管理（headless）
  - Chrome起動 → `http://localhost:9222` にCDP接続 → x.comのCookie取得 → `secrets/x_storage_wansakansai.json` に上書き → Chrome終了
  - 失敗しても非エラー終了（既存Cookieで続行）
- 運用: 毎日のタスク実行時、headlessで起動→Cookie更新→終了。ユーザーには見えない
- ログイン状態はプロファイル（`x_chrome_profile_wansakansai`）に永続保存されるので、タスクのたびに起動しても再ログイン不要
- トラブル時:
  - Cookie失効（パスワード変更等） → 専用Chromeを手動起動して再ログインする必要あり:
    - 手動起動: `"C:\Program Files\Google\Chrome\Application\chrome.exe" --user-data-dir="C:\Users\imao_\.claude\x_chrome_profile_wansakansai"` （debug portなしでもログイン操作は可能）
    - @wansakansaiにログイン → Chrome閉じる → 次回タスクから自動反映
  - CDP接続失敗 → 既存Cookieで投稿試行 → 失敗時はメールに投稿本文が記載されるので手動フォロー
  - **bot検知・アカウントロック（2026-07-10実例）**: 投稿ボタン待ちタイムアウト（`SideNav_NewTweet_Button` 不可視）で失敗し、アクセスが `x.com/account/access`（Cloudflare「Verify you are human」）に飛ぶ場合はbot検知によるロック。**CAPTCHA解除はAIでは代行不可（人間確認）**。手順: ①上記コマンドで専用Chromeを手動起動（AIが起動まで代行可）②ユーザー本人がチェック→解除フロー完了→タイムライン表示を確認して閉じる ③`python "C:/Users/imao_/.claude/refresh_x_cookies.py" --auto wansakansai` でCookie取り直し ④ログイン確認は投稿なしのチェックスクリプトで行う（storage_stateでx.com/homeを開き投稿ボタン有無を見る）。解除直後の即再投稿はしない（Bot感回避。次回定時から自然再開）
  - **★まず投稿なしの確認を流す★** `python "C:/Users/imao_/.claude/x_poster.py" check wansakansai`（uchidokoro も同じ）。ホームが開けて投稿ボタンが見えれば OK。NG の文で「HTTP 403（弾かれた）」「投稿ボタンが出ない（ログイン切れか画面の変更）」を見分ける
  - **画面なしのブラウザの締め出しと画面の作り直し（2026-12-20実例）**: 両アカウントが同じ日に `SideNav_NewTweet_Button` 待ちで失敗し、エラー画像は真っ白。原因は2つ重なっていた。①X が名乗りに `HeadlessChrome` が入ったアクセスを 403（中身が空）で弾くようになった。`user_agent` を変えても `sec-ch-ua` と `navigator.userAgentData` に残るので、`x_poster.py` の `_open_context` と `_new_page`（CDP の `Emulation.setUserAgentOverride`）で全部「Google Chrome」にそろえた ②X の画面が作り直され `data-testid` がほぼ全部消えた。入力欄は `textarea`、投稿画面は `role="dialog"`、左メニューの「ポスト」は `a[href="/compose/post"]`。部品の探し方は `x_poster.py` 冒頭の `POST_LINK` 等にまとめた。**見分け方**: IP の締め出しなら curl でも 403 になる（この時は curl は 200・`sec-ch-ua` に HeadlessChrome を入れた curl だけ 403）。`delete_x_post_search.py` は 2026-12-26 に今の画面に合わせて作り直した（探す所まで実物で確認。消す所は消す投稿が無く未実行）。`delete_x_post.py` は古いままで動かない
  - **再発時の根治策（2026-07-10決定: 初回のため様子見中）**: X公式APIへの移行。無料枠は2026年2月廃止→従量課金（投稿$0.01/通・最低$5チャージ・新規$10バウチャー）で、当サイトの月40通なら**月約60円**。移行時はユーザーが開発者登録＋支払い設定（本人作業）→APIキー受領後にAIが投稿の部品 `x_poster.py` をAPI方式へ書き換え（daily・danger・新スポット・ブログ・季節特集が全部これを使う）・Playwright方式はフォールバック温存。ロックが頻発するようならこれを実施
- 初期セットアップの残骸: `scripts/x_cookies_raw.json`（Cookie-Editor出力、gitignore）は初回のCookie取得のみに使用。現在は未使用

## プロファイルのキャッシュ自動クリア

- 専用Chromeプロファイルのキャッシュが運用で肥大化するため、投稿後に自動削除
- スクリプト: `C:/Users/imao_/.claude/clear_x_cache.py`
- `post_danger_to_x.py` の投稿成功後に `clear_account("wansakansai")` を呼び出す
- 削除対象: `Default/{Cache, Code Cache, GPUCache, DawnCache, DawnGraphiteCache, DawnWebGPUCache, Service Worker/CacheStorage, Service Worker/ScriptCache}`
- Cookie・ログイン情報・履歴・ブックマーク等は**削除しない**（ログイン維持）
- Chromeが動作中なら自動スキップ（プロファイルロック回避）
- 手動実行も可能: `python clear_x_cache.py wansakansai` / `python clear_x_cache.py all`（全アカウント）

## マルチアカウント対応（2アカウント以上でX自動投稿する場合）

- `refresh_x_cookies.py` の `PORTS` 辞書でアカウント別ポート番号を管理
- 現在: `wansakansai=9222`, `uchidokoro=9223`
- 新規アカウント追加時は `PORTS` 辞書に追記。ポート番号はアカウント別に必ず分ける（同時実行時の競合回避）
- プロファイルは `x_chrome_profile_{account}` 形式で分離
