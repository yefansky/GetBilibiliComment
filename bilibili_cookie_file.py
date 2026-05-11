"""B 站 Cookie 文本文件的读写（供登录工具与评论抓取共用）。"""

from __future__ import annotations

import os
from typing import Optional

from bilibili_api.utils.network import Credential

DEFAULT_COOKIE_FILENAME = "bilibili_cookies.txt"


def default_cookie_path() -> str:
    return os.path.join(os.getcwd(), DEFAULT_COOKIE_FILENAME)


def save_credential_txt(path: str, credential: Credential) -> None:
    cookies = credential.get_cookies()
    lines = [
        "# bilibili cookie — 由 bilibili_cookie_login.py 生成，请勿泄露",
        "# 抓取评论时 bilibili_comments.py 会自动读取（可用 --cookie-file 指定路径）",
    ]
    order = ("SESSDATA", "bili_jct", "DedeUserID", "ac_time_value", "buvid3", "buvid4")
    for k in order:
        if k in cookies and cookies[k]:
            lines.append(f"{k}={cookies[k]}")
    for k, v in sorted(cookies.items()):
        if k in order or not v:
            continue
        lines.append(f"{k}={v}")
    text = "\n".join(lines) + "\n"
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def load_credential_txt(path: str) -> Optional[Credential]:
    if not os.path.isfile(path):
        return None
    data: dict[str, str] = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if "=" not in line:
                continue
            k, v = line.split("=", 1)
            k, v = k.strip(), v.strip()
            if k:
                data[k] = v
    sd = data.get("SESSDATA")
    if not sd:
        return None
    return Credential(
        sessdata=sd,
        bili_jct=data.get("bili_jct"),
        dedeuserid=data.get("DedeUserID"),
        ac_time_value=data.get("ac_time_value"),
        buvid3=data.get("buvid3"),
        buvid4=data.get("buvid4"),
    )
