"""
从 B 站视频页 URL 拉取评论正文（依赖 bilibili-api-python，走官方 Web API）。

说明：
- 主入口：本脚本。若未配置有效 Cookie，会自动拉起 bilibili_cookie_login.py 登录窗口。
- 也可单独运行 bilibili_cookie_login.py 手动登录。
- 使用 --no-login-gui 可跳过自动登录（仅少量评论或自备环境变量 SESSDATA）。
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
from typing import AsyncIterator, Iterable, Optional

from bilibili_api import comment, video
from bilibili_api.comment import CommentResourceType, OrderType
from bilibili_api.user import get_self_info
from bilibili_api.utils.network import Credential

from bilibili_cookie_file import DEFAULT_COOKIE_FILENAME, load_credential_txt

BV_RE = re.compile(r"BV[a-zA-Z0-9]{10}")

_LOGIN_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bilibili_cookie_login.py")
_MAX_LOGIN_ROUNDS = 5


def extract_bvid(url_or_bvid: str) -> str:
    s = url_or_bvid.strip()
    m = BV_RE.search(s)
    if not m:
        raise ValueError("未在参数中找到有效的 BV 号（形如 BVxxxxxxxxxx）")
    return m.group(0)


def _credential_from_args(sessdata: Optional[str], bili_jct: Optional[str]) -> Optional[Credential]:
    if not sessdata:
        return None
    return Credential(sessdata=sessdata, bili_jct=bili_jct or None)


def resolve_credential(
    cookie_file: Optional[str],
    sessdata: Optional[str],
    bili_jct: Optional[str],
) -> Optional[Credential]:
    """优先使用 Cookie 文件，其次命令行/环境变量中的 SESSDATA。"""
    seen: set[str] = set()
    raw_paths = [cookie_file, os.path.join(os.getcwd(), DEFAULT_COOKIE_FILENAME)]
    for p in raw_paths:
        if not p:
            continue
        ap = os.path.abspath(p)
        if ap in seen:
            continue
        seen.add(ap)
        cred = load_credential_txt(p)
        if cred is not None and cred.has_sessdata():
            return cred
    return _credential_from_args(sessdata, bili_jct)


def effective_cookie_path(cookie_file: Optional[str]) -> str:
    """与 resolve 逻辑一致：未指定 --cookie-file 时使用当前目录下默认文件名。"""
    if cookie_file:
        return os.path.abspath(cookie_file)
    return os.path.abspath(os.path.join(os.getcwd(), DEFAULT_COOKIE_FILENAME))


async def credential_is_working(cred: Optional[Credential]) -> bool:
    if cred is None or not cred.has_sessdata():
        return False
    try:
        await get_self_info(cred)
        return True
    except Exception:
        return False


def launch_login_gui(cookie_out_path: str) -> None:
    if not os.path.isfile(_LOGIN_SCRIPT):
        print(f"错误：找不到登录脚本 {_LOGIN_SCRIPT}", file=sys.stderr)
        sys.exit(1)
    env = os.environ.copy()
    env["BILIBILI_COOKIE_OUTPUT"] = cookie_out_path
    subprocess.run(
        [sys.executable, _LOGIN_SCRIPT],
        cwd=os.getcwd(),
        env=env,
    )


async def ensure_credential(args: argparse.Namespace) -> Optional[Credential]:
    """
    在需要登录时拉起 GUI，直到 get_self_info 校验通过或达到重试上限。
    若指定 --no-login-gui，则不拉起窗口，仅按原逻辑解析凭据（可为空）。
    """
    if args.no_login_gui:
        return resolve_credential(args.cookie_file, args.sessdata, args.bili_jct)

    out_path = effective_cookie_path(args.cookie_file)
    for round_i in range(_MAX_LOGIN_ROUNDS):
        cred = resolve_credential(args.cookie_file, args.sessdata, args.bili_jct)
        if await credential_is_working(cred):
            return cred
        hint = (
            "未找到有效 Cookie"
            if cred is None or not cred.has_sessdata()
            else "当前 Cookie 已失效或无效"
        )
        print(
            f"{hint}（{round_i + 1}/{_MAX_LOGIN_ROUNDS}），正在打开登录窗口…\n"
            f"保存路径将指向：{out_path}\n"
            "登录成功并保存后，请关闭登录窗口以继续抓取。",
            flush=True,
        )
        launch_login_gui(out_path)

    print(
        "多次尝试后仍无法通过登录校验。请检查网络，或手动运行：\n"
        f"  python {_LOGIN_SCRIPT}\n"
        "也可使用 --no-login-gui 仅匿名抓取少量评论。",
        file=sys.stderr,
    )
    raise SystemExit(1)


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


async def iter_video_comments(
    bvid: str,
    *,
    order: OrderType,
    credential: Optional[Credential],
) -> AsyncIterator[str]:
    v = video.Video(bvid=bvid, credential=credential)
    oid = v.get_aid()
    offset = ""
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
        for line in _iter_reply_texts(reps):
            yield line

        if cur.get("is_end"):
            break
        pr = cur.get("pagination_reply") or {}
        nxt = pr.get("next_offset")
        if not nxt:
            break
        offset = nxt


async def _run(args: argparse.Namespace) -> int:
    bvid = extract_bvid(args.url_or_bvid)
    order = OrderType.TIME if args.sort == "time" else OrderType.LIKE
    cred = await ensure_credential(args)
    sort_label = "最新" if args.sort == "time" else "按赞（热评）"

    lines: list[str] = []
    async for text in iter_video_comments(bvid, order=order, credential=cred):
        lines.append(text)

    if args.json:
        print(json.dumps({"bvid": bvid, "count": len(lines), "comments": lines}, ensure_ascii=False, indent=2))
    else:
        print("========== B 站评论抓取结果 ==========")
        print(f"BV 号: {bvid}")
        print(f"排序: {sort_label}")
        print(f"共抓取: {len(lines)} 条")
        print("----------------------------------------")
        for i, t in enumerate(lines, start=1):
            print(f"[{i}] {t}")
        print("========================================")
    return 0


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass
    parser = argparse.ArgumentParser(description="抓取 B 站视频评论文本")
    parser.add_argument("url_or_bvid", help="视频页完整 URL 或 BV 号")
    parser.add_argument(
        "--sort",
        choices=("time", "like"),
        default="time",
        help="排序：time=最新，like=按赞（热评）",
    )
    parser.add_argument("--json", action="store_true", help="输出 JSON（含条数与列表）")
    parser.add_argument(
        "--cookie-file",
        default=None,
        help=f"由 bilibili_cookie_login.py 保存的 Cookie 文本路径；未指定时若当前目录存在 {DEFAULT_COOKIE_FILENAME} 则自动加载",
    )
    parser.add_argument(
        "--sessdata",
        default=os.environ.get("BILIBILI_SESSDATA"),
        help="Cookie 中的 SESSDATA，用于翻页；也可设环境变量 BILIBILI_SESSDATA（无 Cookie 文件时使用）",
    )
    parser.add_argument("--bili-jct", dest="bili_jct", default=None, help="可选：Cookie 中的 bili_jct")
    parser.add_argument(
        "--no-login-gui",
        action="store_true",
        help="不自动弹出登录窗口；无有效 Cookie 时按未登录抓取（通常只有少量评论）",
    )
    args = parser.parse_args()

    try:
        rc = asyncio.run(_run(args))
        raise SystemExit(rc)
    except ValueError as e:
        print(f"错误: {e}", file=sys.stderr)
        raise SystemExit(2)


if __name__ == "__main__":
    main()
