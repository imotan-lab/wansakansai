"""X投稿の部品 ~/.claude/x_poster.py の「送信ボタンの押し方」を、偽の x.com で試す（本物のXへはつながない）。

使い方: python scripts/test_x_poster_send.py        … 全部の場面を同時に流す（30秒ほど）
        python scripts/test_x_poster_send.py dodge1 … 1場面だけ
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCENES = {  # 場面: (成功するはずか, 送信されるはずの回数)
    "shift": (True, 1),        # 1.1秒後にボタンが下へ動く
    "slow": (True, 1),         # 4秒後に動く
    "nourl": (True, 1),        # リンクなし
    "dodge1": (True, 1),       # 押した瞬間に動いて空振り→押し直して1回だけ送る
    "hang": (False, 1),        # 送ったが画面が閉じない→押し直さない
    "dead": (False, 0),        # 押せたが何も起きない→押し直さない
    "dodge": (False, 0),       # 何度も空振り→3回であきらめる
    "dodgeclose": (False, 0),  # 空振りで画面が閉じた→成功と言わない
}
# 入力欄が前の形（contenteditable の div・1行が1つの箱）の画面でも同じに動くか。Xはアカウントや日で両方の形が出る（2027-01-01）
SCENES.update({"old_" + s: SCENES[s] for s in ("shift", "nourl", "dodge1", "hang", "dodge", "dodgeclose")})
sys.stdout.reconfigure(encoding="utf-8")
if len(sys.argv) < 2:
    runs = [subprocess.Popen([sys.executable, __file__, s], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            for s in SCENES]
    bad = 0
    for s, r in zip(SCENES, runs):
        out = r.communicate(timeout=120)[0].decode("utf-8", "replace")
        line = [x for x in out.splitlines() if x.startswith("###")]
        print(line[0] if line else f"### {s}: 結果が出なかった\n{out[-600:]}")
        bad += r.returncode != 0
    print("全部合格" if not bad else f"不合格 {bad}件")
    sys.exit(1 if bad else 0)

sys.path.insert(0, "C:/Users/imao_/.claude")
import x_poster as X  # noqa: E402

scene = sys.argv[1]
X.SECRETS_DIR = Path(tempfile.gettempdir())  # 失敗時の画面写しを本番の置き場に書かない

PAGE = """<!doctype html><meta charset=utf-8><body style="margin:0">
<div role=dialog style="position:absolute;left:300px;top:50px;width:600px">
%s
<div id=card style="height:0;background:#ddd"></div>
<button id=b style="width:90px;height:36px;display:block">ポスト</button></div>
<script>
const scene = "%s", d = document.querySelector('[role=dialog]'), t = document.getElementById('t'),
      c = document.getElementById('card'), b = document.getElementById('b');
let typed = false, over = 0;
if (t.tagName !== 'TEXTAREA') {   // 前の形: 打った字を自分で受け取り、1行ごとの箱に描き直す
  let lines = [''];
  t.draw = function () {
    t.textContent = '';
    lines.forEach(function (s) {
      const k = document.createElement('div'); k.dataset.block = 'true';
      if (s) k.textContent = s; else k.appendChild(document.createElement('br'));
      t.appendChild(k);
    });
    getSelection().selectAllChildren(t); getSelection().collapseToEnd();
  };
  t.addEventListener('beforeinput', function (e) {
    e.preventDefault();
    if (e.inputType === 'insertText') lines[lines.length - 1] += e.data;
    else if (e.inputType === 'insertParagraph' || e.inputType === 'insertLineBreak') lines.push('');
    t.value = lines.join('\\n'); t.draw(); t.dispatchEvent(new Event('input'));
  });
}
function grow(px) { c.style.height = px + 'px'; }
t.addEventListener('input', function () {
  if (!typed && t.value.includes('html')) {
    typed = true;
    if (scene === 'shift' || scene === 'hang' || scene === 'dead') setTimeout(function () { grow(290); }, 1100);
    if (scene === 'slow') setTimeout(function () { grow(290); }, 4000);
  }
});
// 押す直前にボタンが逃げる
b.addEventListener('mousedown', function () {
  over += 1;
  if (scene === 'dodge1' && over === 1) grow(290);
  if (scene === 'dodge') grow(over %% 2 ? 290 : 100);
  if (scene === 'dodgeclose') grow(290);
});
d.addEventListener('click', function (e) { if (e.target === b || t.contains(e.target)) return; if (scene === 'dodgeclose') d.remove(); });
b.addEventListener('click', function () {
  if (scene === 'dead') return;
  fetch('/i/api/send', {method: 'POST', body: JSON.stringify({v: t.value})}).then(function () {
    if (scene !== 'hang') d.remove();
  });
});
</script>""" % ('<div id=t contenteditable=true role=textbox data-testid=tweetTextarea_0 style="width:500px;height:200px"></div>'
               if scene.startswith("old_") else '<textarea id=t style="width:500px;height:200px"></textarea>',
               scene.removeprefix("old_"))

sent = []


def fake_context(p, account, headless=True):
    br = p.chromium.launch(headless=True)
    ctx = br.new_context(viewport={"width": 1280, "height": 800})

    def handle(route):
        r = route.request
        if r.method == "POST":
            sent.append(r.post_data)
            route.fulfill(status=200, body="{}")
        else:
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=PAGE)
    ctx.route("**/*", handle)
    return br, ctx


X._open_context = fake_context
X._new_page = lambda ctx: ctx.new_page()
text = "テスト公園（滋賀）\n・入場無料\nhttps://wansakansai.com/spots/x.html\n#わんさかんさい"
if scene.endswith("nourl"):
    text = "テスト公園（滋賀）\n・入場無料"
ok, msg = X.post_tweet("wansakansai", text, wait_seconds=0)
want = SCENES[scene]
same = all(json.loads(s)["v"] == text for s in sent)   # 送った本文が打つはずの本文と同じか
good = (ok, len(sent)) == want and same
print(f"### {scene}: 成功={ok} 送信回数={len(sent)} 期待={want} 本文一致={same} {'合格' if good else '不合格'} / {msg.splitlines()[0]}")
sys.exit(0 if good else 1)
