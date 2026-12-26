# -*- coding: utf-8 -*-
"""データのファイルを、途中で切れない形で書く部品（2026-12-26）。

じかに上書きすると、書いている最中に止まった時にファイルが途中で切れ、次のタスクが読めずに落ちる。
同じ場所の一時ファイルに書き終えてから、本物と置き換える。
"""
import json
import time
from pathlib import Path


def write_text(path, text):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    for i in range(5):
        try:
            tmp.replace(path)
            return
        except PermissionError:   # ほかのソフトが一瞬だけ開いている時がある
            if i == 4:
                raise
            time.sleep(0.3)


def write_json(path, data):
    write_text(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
