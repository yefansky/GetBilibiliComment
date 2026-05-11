"""
单文件粘贴到 Dify「代码」节点：整份复制即可。
依赖：bilibili-api-python、aiohttp（见同目录 requirements.txt）

输入：url, cookie_string；可选 sort（time / like）
输出：success, bvid, count, comments, comments_text, error
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Iterable, Optional

from bilibili_api import comment, video
from bilibili_api.comment import CommentResourceType, OrderType
from bilibili_api.utils.network import Credential

BV_RE = re.compile(r"BV[a-zA-Z0-9]{10}")


def main(
    url: str,
    cookie_string: str,
    sort: str = "time",
) -> dict[str, Any]:
    """Dify 节点入口（本函数在文件最上方，方便粘贴后对准入口）。"""
    try:
        bvid = _extract_bvid(url)
        cred = _parse_cookie_string(cookie_string)
        lines = asyncio.run(_fetch_all_comments(bvid, cred, sort=sort or "time"))
        text = "\n".join(lines)
        return {
            "success": True,
            "bvid": bvid,
            "count": len(lines),
            "comments": lines,
            "comments_text": text,
            "error": None,
        }
    except Exception as e:
        return {
            "success": False,
            "bvid": None,
            "count": 0,
            "comments": [],
            "comments_text": "",
            "error": str(e),
        }


def _extract_bvid(url_or_bvid: str) -> str:
    s = (url_or_bvid or "").strip()
    m = BV_RE.search(s)
    if not m:
        raise ValueError("未找到有效的 BV 号（形如 BVxxxxxxxxxx）")
    return m.group(0)


def _parse_cookie_string(cookie_str: str) -> Credential:
    """
    Cookie 字符串 -> Credential。
    支持：多行 KEY=VALUE、分号分隔、JSON 对象；至少需要 SESSDATA。
    """
    s = (cookie_str or "").strip()
    if not s:
        raise ValueError("cookie_string 为空")

    data: dict[str, str] = {}
    if s.startswith("{"):
        obj = json.loads(s)
        if not isinstance(obj, dict):
            raise ValueError("Cookie JSON 必须是对象")
        data = {str(k): ("" if v is None else str(v)) for k, v in obj.items()}
    else:
        for part in re.split(r"[\n\r;]+", s):
            part = part.strip()
            if not part or part.startswith("#"):
                continue
            if "=" not in part:
                continue
            k, v = part.split("=", 1)
            k, v = k.strip(), v.strip()
            if k:
                data[k] = v

    sess = data.get("SESSDATA")
    if not sess:
        raise ValueError("cookie_string 中未找到 SESSDATA")

    return Credential(
        sessdata=sess,
        bili_jct=data.get("bili_jct"),
        dedeuserid=data.get("DedeUserID") or data.get("DedeUserId"),
        ac_time_value=data.get("ac_time_value"),
        buvid3=data.get("buvid3"),
        buvid4=data.get("buvid4"),
    )


def _iter_reply_texts(replies: Optional[Iterable[dict]]) -> list[str]:
    out: list[str] = []
    if not replies:
        return out
    for r in replies:
        content = (r or {}).get("content") or {}
        msg = content.get("message")
        if isinstance(msg, str) and msg.strip():
            out.append(msg.strip())
        nested = (r or {}).get("replies") or []
        out.extend(_iter_reply_texts(nested))
    return out


async def _fetch_all_comments(
    bvid: str,
    credential: Credential,
    *,
    sort: str = "time",
) -> list[str]:
    order = OrderType.TIME if sort == "time" else OrderType.LIKE
    v = video.Video(bvid=bvid, credential=credential)
    oid = v.get_aid()
    offset = ""
    lines: list[str] = []
    while True:
        res = await comment.get_comments_lazy(
            oid=oid,
            type_=CommentResourceType.VIDEO,
            offset=offset,
            order=order,
            credential=credential,
        )
        cur = res.get("cursor") or {}
        reps = res.get("replies") or []
        lines.extend(_iter_reply_texts(reps))
        if cur.get("is_end"):
            break
        pr = cur.get("pagination_reply") or {}
        nxt = pr.get("next_offset")
        if not nxt:
            break
        offset = nxt
    return lines
