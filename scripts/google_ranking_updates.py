#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Google の検索順位の大きな更新（コアアップデート・スパムアップデートなど）の一覧を、公式から取る（2026-12-08）。

週次レポートで、クリックや順位がそろって動いた週が Google 側の更新と重なっていないかを見るため。
2026年11月の減少を「外出する人が減った週かも」と推測していたが、実際は11月のコアアップデート
（11/10〜11/24）の途中でトップページの順位が落ちていた。更新の時期を知らないと、原因を取り違える。

出典: Google 検索ステータス ダッシュボード（https://status.search.google.com/）の incidents.json。
service_name が Ranking のものだけを使う（Serving などの障害は順位の更新ではない）。

使い方:
  python scripts/google_ranking_updates.py --out "C:/Users/imao_/.claude/logs/wansakansai_seo_updates_YYYY-MM-DD.json"
出力: {"fetched_at", "source", "items": [{"name", "begin", "end", "state", "note"}]}
  begin・end は日本時間の日付（YYYY-MM-DD）。end が null は進行中か予告。
  state: "完了" / "進行中" / "予告"（予告＝始まりの日がまだ来ていない、または本文が Preannounced）
  予告は begin を null にし、予告した日を announced に入れる（予告の日は順位が動き始めた日ではないため）
終了コード: 0＝取れた／1＝取れなかった（出力ファイルは書かない。タスクは更新の欄を「取れず」にして先へ進む）
"""
import argparse
import datetime as dt
import io
import json
import os
import sys
import urllib.request

URL = "https://status.search.google.com/incidents.json"
JST = dt.timezone(dt.timedelta(hours=9))


def log(msg):
    print("[" + dt.datetime.now().strftime("%Y/%m/%d %H:%M:%S") + "] " + msg, flush=True)


def jst_date(s):
    if not s:
        return None
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(JST).date().isoformat()


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--timeout", type=int, default=30)
    a = ap.parse_args()

    log("[updates] 取得開始 " + URL)
    raw = None
    for i in range(3):
        try:
            req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (weekly-report)"})
            raw = urllib.request.urlopen(req, timeout=a.timeout).read()
            break
        except Exception as e:  # 通信の失敗は3回まで試す
            log(f"[updates] 取得失敗 {i + 1}回目: {type(e).__name__}: {e}")
    if raw is None:
        log("[updates] 取れず（3回とも失敗）")
        return 1
    try:
        incidents = json.loads(raw)
        assert isinstance(incidents, list)
    except Exception as e:
        log(f"[updates] 取れず（形が想定と違う）: {type(e).__name__}: {e}")
        return 1

    today = dt.datetime.now(JST).date().isoformat()
    items = []
    for x in incidents:
        if x.get("service_name") != "Ranking":
            continue
        begin, end = jst_date(x.get("begin")), jst_date(x.get("end"))
        text = ((x.get("most_recent_update") or {}).get("text") or "").strip()
        if end:
            state = "完了"
        elif (begin and begin > today) or text.lower().startswith("preannounced"):
            state = "予告"
        else:
            state = "進行中"
        # 予告の begin は「予告した日」で、順位が動き始めた日ではない。重なりの判定に使わないよう announced に分ける
        announced = None
        if state == "予告":
            announced, begin = begin, None
        items.append({"name": x.get("external_desc", ""), "begin": begin, "end": end, "state": state,
                      "announced": announced, "note": text[:200]})
    items.sort(key=lambda r: r["begin"] or r["announced"] or "", reverse=True)
    out = {"fetched_at": dt.datetime.now(JST).isoformat(timespec="seconds"), "source": URL, "items": items}
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    json.dump(out, io.open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log(f"[updates] 取得 {len(items)}件（Ranking のみ）→ {a.out}")
    for r in items[:4]:
        when = f"予告 {r['announced']}" if r["state"] == "予告" else f"{r['begin']}〜{r['end'] or ''} {r['state']}"
        log(f"[updates] {r['name']} {when}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
