// ===== トップの検索（2026-12-26） =====
// 名前・別名・住所のほかに、市町村の読み（「たかつき」）・条件の言葉（「ドッグラン」「紅葉」）・
// 広い地名（「琵琶湖」「淡路島」）でも探せる。言葉を空白で区切ると、全部に当てはまる所だけを出す。
// 使うのは js/app.js だけ。common.js の dogSizeAllows / dogRunSizeAllows を使う。

// 関西の市区町村の読み（日本郵便の郵便番号検索のページから作った。郡は付けない）
const CITY_YOMI = '甲良町:こうらちょう 多賀町:たがちょう 豊郷町:とよさとちょう 愛荘町:あいしょうちょう 近江八幡市:おうみはちまんし 大津市:おおつし 日野町:ひのちょう 竜王町:りゅうおうちょう 草津市:くさつし 甲賀市:こうかし 湖南市:こなんし 高島市:たかしまし 長浜市:ながはまし 東近江市:ひがしおうみし 彦根市:ひこねし 米原市:まいばらし 守山市:もりやまし 野洲市:やすし 栗東市:りっとうし 綾部市:あやべし 宇治市:うじし 大山崎町:おおやまざきちょう 亀岡市:かめおかし 木津川市:きづがわし 京田辺市:きょうたなべし 京丹後市:きょうたんごし 京都市:きょうとし 右京区:うきょうく 上京区:かみぎょうく 北区:きたく 左京区:さきょうく 下京区:しもぎょうく 中京区:なかぎょうく 西京区:にしきょうく 東山区:ひがしやまく 伏見区:ふしみく 南区:みなみく 山科区:やましなく 久御山町:くみやまちょう 城陽市:じょうようし 笠置町:かさぎちょう 精華町:せいかちょう 南山城村:みなみやましろむら 和束町:わづかちょう 井手町:いでちょう 宇治田原町:うじたわらちょう 長岡京市:ながおかきょうし 南丹市:なんたんし 福知山市:ふくちやまし 京丹波町:きょうたんばちょう 舞鶴市:まいづるし 宮津市:みやづし 向日市:むこうし 八幡市:やわたし 伊根町:いねちょう 与謝野町:よさのちょう 池田市:いけだし 泉大津市:いずみおおつし 泉佐野市:いずみさのし 和泉市:いずみし 茨木市:いばらきし 大阪狭山市:おおさかさやまし 大阪市:おおさかし 旭区:あさひく 阿倍野区:あべのく 生野区:いくのく 此花区:このはなく 城東区:じょうとうく 住之江区:すみのえく 住吉区:すみよしく 大正区:たいしょうく 中央区:ちゅうおうく 鶴見区:つるみく 天王寺区:てんのうじく 浪速区:なにわく 西区:にしく 西成区:にしなりく 西淀川区:にしよどがわく 東住吉区:ひがしすみよしく 東成区:ひがしなりく 東淀川区:ひがしよどがわく 平野区:ひらのく 福島区:ふくしまく 港区:みなとく 都島区:みやこじまく 淀川区:よどがわく 貝塚市:かいづかし 柏原市:かしわらし 交野市:かたのし 門真市:かどまし 河内長野市:かわちながのし 岸和田市:きしわだし 堺市:さかいし 堺区:さかいく 中区:なかく 東区:ひがしく 美原区:みはらく 四條畷市:しじょうなわてし 吹田市:すいたし 摂津市:せっつし 熊取町:くまとりちょう 田尻町:たじりちょう 岬町:みさきちょう 泉南市:せんなんし 忠岡町:ただおかちょう 高石市:たかいしし 高槻市:たかつきし 大東市:だいとうし 豊中市:とよなかし 豊能町:とよのちょう 能勢町:のせちょう 富田林市:とんだばやしし 寝屋川市:ねやがわし 羽曳野市:はびきのし 阪南市:はんなんし 東大阪市:ひがしおおさかし 枚方市:ひらかたし 藤井寺市:ふじいでらし 松原市:まつばらし 島本町:しまもとちょう 河南町:かなんちょう 太子町:たいしちょう 千早赤阪村:ちはやあかさかむら 箕面市:みのおし 守口市:もりぐちし 八尾市:やおし 相生市:あいおいし 明石市:あかしし 上郡町:かみごおりちょう 赤穂市:あこうし 朝来市:あさごし 芦屋市:あしやし 尼崎市:あまがさきし 淡路市:あわじし 伊丹市:いたみし 小野市:おのし 加古川市:かこがわし 稲美町:いなみちょう 播磨町:はりまちょう 加西市:かさいし 加東市:かとうし 川西市:かわにしし 猪名川町:いながわちょう 市川町:いちかわちょう 神河町:かみかわちょう 福崎町:ふくさきちょう 神戸市:こうべし 須磨区:すまく 垂水区:たるみく 長田区:ながたく 灘区:なだく 東灘区:ひがしなだく 兵庫区:ひょうごく 佐用町:さようちょう 三田市:さんだし 宍粟市:しそうし 洲本市:すもとし 多可町:たかちょう 高砂市:たかさごし 宝塚市:たからづかし たつの市:たつのし 丹波篠山市:たんばささやまし 丹波市:たんばし 豊岡市:とよおかし 西宮市:にしのみやし 西脇市:にしわきし 姫路市:ひめじし 香美町:かみちょう 新温泉町:しんおんせんちょう 三木市:みきし 南あわじ市:みなみあわじし 養父市:やぶし 安堵町:あんどちょう 斑鳩町:いかるがちょう 三郷町:さんごうちょう 平群町:へぐりちょう 生駒市:いこまし 曽爾村:そにむら 御杖村:みつえむら 宇陀市:うだし 橿原市:かしはらし 香芝市:かしばし 葛城市:かつらぎし 王寺町:おうじちょう 河合町:かわいちょう 上牧町:かんまきちょう 広陵町:こうりょうちょう 五條市:ごじょうし 御所市:ごせし 桜井市:さくらいし 川西町:かわにしちょう 田原本町:たわらもとちょう 三宅町:みやけちょう 明日香村:あすかむら 高取町:たかとりちょう 天理市:てんりし 奈良市:ならし 大和郡山市:やまとこおりやまし 大和高田市:やまとたかだし 山添村:やまぞえむら 大淀町:おおよどちょう 上北山村:かみきたやまむら 川上村:かわかみむら 黒滝村:くろたきむら 下市町:しもいちちょう 下北山村:しもきたやまむら 天川村:てんかわむら 十津川村:とつかわむら 野迫川村:のせがわむら 東吉野村:ひがしよしのむら 吉野町:よしのちょう 有田川町:ありだがわちょう 広川町:ひろがわちょう 湯浅町:ゆあさちょう 有田市:ありだし かつらぎ町:かつらぎちょう 九度山町:くどやまちょう 高野町:こうやちょう 岩出市:いわでし 紀美野町:きみのちょう 海南市:かいなんし 紀の川市:きのかわし 御坊市:ごぼうし 新宮市:しんぐうし 田辺市:たなべし 上富田町:かみとんだちょう 白浜町:しらはまちょう すさみ町:すさみちょう 橋本市:はしもとし 北山村:きたやまむら 串本町:くしもとちょう 古座川町:こざがわちょう 太地町:たいじちょう 那智勝浦町:なちかつうらちょう 印南町:いなみちょう 日高川町:ひだかがわちょう 日高町:ひだかちょう みなべ町:みなべちょう 美浜町:みはまちょう 由良町:ゆらちょう 和歌山市:わかやまし';

function createSpotSearch(spots) {
  const PREF_YOMI = { 大阪府: 'おおさかふ', 京都府: 'きょうとふ', 兵庫県: 'ひょうごけん', 奈良県: 'ならけん', 滋賀県: 'しがけん', 和歌山県: 'わかやまけん' };
  const yomi = {};
  CITY_YOMI.split(' ').forEach(x => {
    const i = x.indexOf(':');
    yomi[x.slice(0, i)] = x.slice(i + 1);
  });
  const cities = Object.keys(yomi).sort((a, b) => b.length - a.length);

  // 書き方の違いをそろえる（全角半角・カタカナとひらがな・小さい字・記号）
  function norm(str) {
    return String(str || '').normalize('NFKC').toLowerCase()
      .replace(/[ァ-ヶ]/g, ch => String.fromCharCode(ch.charCodeAt(0) - 0x60))
      .replace(/[ぁぃぅぇぉっゃゅょゎ]/g, ch => String.fromCharCode(ch.charCodeAt(0) + 1))
      .replace(/ゖ/g, 'け')
      .replace(/[・\-‐−\s'’]/g, '');
  }
  // 「琵琶湖」「びわ湖」「びわこ」は同じ言葉として扱う（元の書き方でも探せるよう、置き換えずに両方持つ）
  const lake = t => t.replace(/琵琶湖|びわ湖/g, 'びわこ');

  // 住所の頭から、市町村・区と読みを取り出す（「東大阪市」を「大阪市」と読まない）
  function readAddress(address) {
    const out = { city: '', yomi: [] };
    const a = address || '';
    const pref = Object.keys(PREF_YOMI).find(p => a.startsWith(p));
    if (!pref) return out;
    out.yomi.push(PREF_YOMI[pref]);
    let rest = a.slice(pref.length);
    let city = cities.find(c => rest.startsWith(c));
    if (!city) {
      rest = rest.replace(/^.{1,4}?郡/, '');
      city = cities.find(c => rest.startsWith(c));
    }
    if (!city) return out;
    out.city = norm(city);
    rest = rest.slice(city.length);
    const ward = cities.find(c => c.endsWith('区') && rest.startsWith(c));
    // 続けて打っても（「こうべしきたく」）途中からでも当たるよう、頭の位置を変えて持つ
    const tail = yomi[city] + (ward ? yomi[ward] : '');
    out.yomi = [PREF_YOMI[pref] + tail, tail, ...(ward ? [yomi[ward]] : [])].map(norm);
    return out;
  }

  const cityWords = new Set(cities.filter(c => c.endsWith('市')).map(norm));
  const both = t => (lake(t) === t ? [t] : [t, lake(t)]);
  const index = new Map(spots.map(s => {
    const { city, yomi: read } = readAddress(s.address);
    return [s, { names: [s.name, ...(s.aliases || [])].map(norm).flatMap(both), address: norm(s.address), city, yomi: read }];
  }));
  // 住所に言葉が入っているか。「大阪市」で東大阪市を出さない
  function inAddress(ix, word) {
    const a = cityWords.has(word) && ix.city && ix.city !== word ? ix.address.replace(ix.city, '') : ix.address;
    return a.includes(word);
  }

  // 住所の市町村名とは別の、広い地名
  const AREAS = [
    { words: ['琵琶湖', 'びわ湖', 'びわこ'], test: /^滋賀県(大津市|草津市|守山市|野洲市|近江八幡市|彦根市|米原市|長浜市|高島市)/ },
    { words: ['淡路島', '淡路', 'あわじしま', 'あわじ'], test: /^兵庫県(淡路市|洲本市|南あわじ市)/ },
    { words: ['南紀', 'なんき'], test: /^和歌山県(田辺市|新宮市|西牟婁郡|東牟婁郡)/ },
    { words: ['丹後', 'たんご'], test: /^京都府(京丹後市|宮津市|舞鶴市|与謝郡)/ },
  ].map(a => ({ words: a.words.map(norm), test: a.test }));

  // 条件の言葉。意味は「条件で絞り込む」の札（app.js の FILTER_GROUPS）と同じ
  const has = (s, t) => (s.tags || []).includes(t);
  const run = s => !!(s.dogRun && s.dogRun.available);
  const park = s => !!(s.parking && s.parking.available);
  const DOGRUN = ['ドッグラン', 'ドックラン'].map(norm);
  const PARKING = ['駐車場', 'ちゅうしゃじょう', 'パーキング'].map(norm);
  // all は一緒に打たれた言葉、chipRun は「ドッグラン」の札を押しているか
  const isRun = w => w.includes(DOGRUN[0]) || w.includes(DOGRUN[1]);
  const runFree = s => run(s) && !!s.dogRun.free;
  const wantsRun = (all, chipRun) => !!chipRun || all.some(isRun);
  // ドッグランを探している時は、ドッグランだけのサイズの制限も見る
  const sizeOk = size => (s, all, chipRun) => dogSizeAllows(s, size) && (!wantsRun(all, chipRun) || dogRunSizeAllows(s, size));
  const RIVER = /川|渓|清流/;
  const INDOOR = /屋内|室内|屋根|全天候/;
  const CONDITIONS = [
    { words: DOGRUN, test: run },
    { words: ['無料ドッグラン', 'ドッグラン無料'], test: runFree },
    { words: PARKING, test: park },
    { words: ['無料駐車場', '駐車場無料'], test: s => park(s) && !!s.parking.free },
    { words: ['入場無料', '入園無料'], test: s => !!(s.admission && s.admission.free) },
    // 「無料」は、一緒に打った言葉が何かで意味が変わる
    { words: ['無料', 'むりょう'], test: (s, all, chipRun) => {
      const r = wantsRun(all, chipRun);
      const p = all.some(w => PARKING.includes(w));
      if (!r && !p) return !!(s.admission && s.admission.free);
      return (!r || runFree(s)) && (!p || (park(s) && !!s.parking.free));
    } },
    { words: ['桜', 'さくら', '花見', 'お花見', '桜の名所'], test: s => has(s, 'sakura') },
    { words: ['紅葉', 'もみじ', 'こうよう', '紅葉狩り', '紅葉の名所'], test: s => has(s, 'koyo') },
    { words: ['水遊び', 'みずあそび', '水あそび'], test: s => has(s, 'water') },
    // 海やプールの所を外す。川があっても犬が入れない所も外す
    { words: ['川遊び', 'かわあそび', '川あそび'], test: s => has(s, 'water') && RIVER.test(s.remarks || '') && !/川[^。]*入水不可/.test(s.remarks || '') },
    { words: ['雨', '雨の日', '雨でもok'], test: s => has(s, 'rain') },
    // ドッグランと一緒なら、ドッグランそのものが屋内か屋根付きの所だけ
    { words: ['屋内', '室内'], test: (s, all, chipRun) => (wantsRun(all, chipRun) ? run(s) && INDOOR.test((s.dogRun.detail || '').replace(/屋根付きテラス/g, '')) : has(s, 'rain')) },
    { words: ['トイレ', '御手洗い', 'お手洗い'], test: s => !!(s.toilet && s.toilet.available) },
    { words: ['宿泊専用'], test: s => has(s, 'stay-only') },
    { words: ['宿', '宿泊', '泊まれる', '泊まれる宿', '宿泊可', 'お泊まり', 'ホテル', '旅館'], test: s => has(s, 'stay-ok') || has(s, 'stay-only') },
    { words: ['大型犬', '大型犬ok'], test: sizeOk('large') },
    { words: ['中型犬', '中型犬ok'], test: sizeOk('medium') },
    { words: ['小型犬', '小型犬ok'], test: sizeOk('small') },
    { words: ['小型犬のみ', '小型犬だけ', '小型犬専用'], test: s => !dogSizeAllows(s, 'medium') },
  ].map(c => ({ words: c.words.map(norm), test: c.test }));

  // どのスポットにも当てはまる言葉（「白浜 犬連れ」の「犬連れ」）
  const EVERY = ['犬', '犬連れ', '犬連れok', '犬ok', '犬同伴', '犬同伴ok', '犬と', '愛犬', 'わんこ', 'ワンコ', 'ペット', 'ペット可', 'ペットok', 'ペット同伴', '関西', 'お出かけ', 'おでかけ', 'スポット', 'おすすめ'].map(norm);
  const SAME = [['カフェ', 'cafe', '喫茶'].map(norm)];

  function matches(s, word, all, chipRun) {
    const ix = index.get(s);
    if (EVERY.includes(word)) return true;
    const same = SAME.find(g => g.includes(word)) || [word];
    if (same.some(w => both(w).some(v => ix.names.some(t => t.includes(v)) || inAddress(ix, v)))) return true;
    if (word.length >= 2 && ix.yomi.some(y => y.startsWith(word))) return true;
    if (AREAS.some(a => a.words.includes(word) && a.test.test(s.address || ''))) return true;
    return CONDITIONS.some(c => c.words.includes(word) && c.test(s, all, chipRun));
  }

  // 「京都の紅葉」「高槻ドッグラン」「白浜周辺」のように続けて打たれた言葉を、後ろから分ける
  const TAILS = [...CONDITIONS.flatMap(c => c.words), ...EVERY].filter(w => w.length >= 2).sort((a, b) => b.length - a.length);
  function splitWord(word) {
    const out = [];
    let rest = word;
    for (let i = 0; i < 6 && rest; i++) {
      const cut = rest.replace(/(周辺|付近|近く|方面|エリア|えりあ)$/, '').replace(/[のでとにへ]$/, '');
      if (cut && !EVERY.includes(rest)) rest = cut;
      const tail = TAILS.find(t => rest.endsWith(t));
      if (!tail) break;
      out.push(tail);
      rest = rest.slice(0, -tail.length);
    }
    if (rest) out.push(rest);
    return out;
  }

  const toWords = query => String(query || '').normalize('NFKC')
    .replace(/([ドど][ッっツつ][グぐクく])\s+([ラら][ンん])/g, '$1$2') // 「ドッグ ラン」は1つの言葉
    .split(/[\s、,]+/).map(norm).filter(Boolean);

  // 検索の言葉に当てはまるスポットの集まりを返す。chipRun は「ドッグラン」の札を押しているか
  function find(query, chipRun) {
    const words = toWords(query);
    if (!words.length) return new Set(spots);
    const joined = words.join('');
    const all = ws => spots.filter(s => ws.every(w => matches(s, w, ws, chipRun)));
    let hit = [...all([joined]), ...(words.length > 1 ? all(words) : [])];
    if (!hit.length) hit = all(words.flatMap(splitWord));
    return new Set(hit);
  }
  // ドッグランを探す言葉が入っているか（app.js が、犬のサイズの札の判定に使う）
  find.wantsRun = query => wantsRun(toWords(query));
  return find;
}
