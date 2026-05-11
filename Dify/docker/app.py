from __future__ import annotations

import asyncio
import base64
import tempfile
import time
import uuid
from pathlib import Path

from bilibili_api.login_v2 import QrCodeLogin, QrCodeLoginEvents
from flask import Flask, jsonify, render_template_string, request

app = Flask(__name__)

SESSIONS: dict[str, dict] = {}
SESSION_TTL_SECONDS = 600

PAGE_HTML = """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>B站 Cookie 提取</title>
  <style>
    body { font-family: Arial, sans-serif; margin: 24px; max-width: 760px; }
    button { margin-right: 8px; margin-bottom: 8px; padding: 8px 12px; }
    #qrcode { margin-top: 12px; width: 280px; height: 280px; border: 1px solid #ddd; object-fit: contain; }
    #status { margin-top: 12px; padding: 10px; background: #f6f8fa; border-radius: 6px; }
    #cookie { width: 100%; height: 140px; margin-top: 12px; }
  </style>
</head>
<body>
  <h2>B站 Cookie 提取网页</h2>
  <p>点击生成二维码，扫码后自动轮询状态。成功后页面会展示 Cookie，可一键复制。</p>

  <button id="genBtn">生成二维码</button>
  <button id="copyBtn" disabled>一键复制 Cookie</button>

  <div id="status">状态：未开始</div>
  <img id="qrcode" alt="二维码会显示在这里" />
  <textarea id="cookie" placeholder="登录成功后会显示 Cookie" readonly></textarea>

  <script>
    let sessionId = null;
    let pollTimer = null;

    const genBtn = document.getElementById("genBtn");
    const copyBtn = document.getElementById("copyBtn");
    const statusEl = document.getElementById("status");
    const qrEl = document.getElementById("qrcode");
    const cookieEl = document.getElementById("cookie");

    function setStatus(text) {
      statusEl.textContent = "状态：" + text;
    }

    function stopPoll() {
      if (pollTimer) {
        clearInterval(pollTimer);
        pollTimer = null;
      }
    }

    async function generateQr() {
      stopPoll();
      cookieEl.value = "";
      copyBtn.disabled = true;
      setStatus("正在生成二维码...");
      const res = await fetch("/api/generate", { method: "POST" });
      const data = await res.json();
      if (!data.ok) {
        setStatus("生成失败：" + data.error);
        return;
      }
      sessionId = data.session_id;
      qrEl.src = "data:image/png;base64," + data.qr_base64;
      setStatus("二维码已生成，请扫码");
      pollTimer = setInterval(pollStatus, 1500);
    }

    async function pollStatus() {
      if (!sessionId) return;
      const res = await fetch("/api/poll?session_id=" + encodeURIComponent(sessionId));
      const data = await res.json();
      if (!data.ok) {
        setStatus("轮询失败：" + data.error);
        stopPoll();
        return;
      }

      setStatus(data.status_text);
      if (data.cookie_string) {
        cookieEl.value = data.cookie_string;
        copyBtn.disabled = false;
        stopPoll();
      }
      if (data.done || data.expired) {
        stopPoll();
      }
    }

    async function copyCookie() {
      if (!cookieEl.value) return;
      try {
        await navigator.clipboard.writeText(cookieEl.value);
        setStatus("Cookie 已复制到剪贴板");
      } catch (e) {
        cookieEl.select();
        document.execCommand("copy");
        setStatus("Cookie 已复制（兼容模式）");
      }
    }

    genBtn.addEventListener("click", generateQr);
    copyBtn.addEventListener("click", copyCookie);
  </script>
</body>
</html>
"""


def _cleanup_sessions() -> None:
    now = time.time()
    expired = [sid for sid, info in SESSIONS.items() if now - info["created_at"] > SESSION_TTL_SECONDS]
    for sid in expired:
        SESSIONS.pop(sid, None)


def _event_to_text(event) -> str:
    if event == QrCodeLoginEvents.SCAN:
        return "已扫码，请在手机上确认"
    if event == QrCodeLoginEvents.CONF:
        return "请在手机上点击确认登录"
    if event == QrCodeLoginEvents.TIMEOUT:
        return "二维码已过期，请重新生成"
    if event == QrCodeLoginEvents.DONE:
        return "登录成功"
    return f"状态：{event}"


def _cookie_from_cred(cred) -> str:
    cookies = cred.get_cookies()
    return "; ".join(f"{k}={v}" for k, v in cookies.items() if v)


@app.get("/")
def index():
    return render_template_string(PAGE_HTML)


@app.post("/api/generate")
def api_generate():
    try:
        _cleanup_sessions()
        qr = asyncio.run(_gen_qr())
        qr_path = Path(tempfile.gettempdir()) / "qrcode.png"
        qr_bytes = qr_path.read_bytes()
        session_id = str(uuid.uuid4())
        SESSIONS[session_id] = {
            "qr": qr,
            "created_at": time.time(),
            "cookie_string": "",
            "done": False,
        }
        return jsonify(
            {
                "ok": True,
                "session_id": session_id,
                "qr_base64": base64.b64encode(qr_bytes).decode("ascii"),
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


@app.get("/api/poll")
def api_poll():
    session_id = request.args.get("session_id", "")
    info = SESSIONS.get(session_id)
    if not info:
        return jsonify({"ok": False, "error": "会话不存在或已过期"})
    if time.time() - info["created_at"] > SESSION_TTL_SECONDS:
        SESSIONS.pop(session_id, None)
        return jsonify({"ok": False, "error": "会话已过期，请重新生成二维码"})

    if info["done"]:
        return jsonify(
            {
                "ok": True,
                "status_text": "登录成功",
                "cookie_string": info["cookie_string"],
                "done": True,
                "expired": False,
            }
        )

    try:
        event = asyncio.run(info["qr"].check_state())
        if event == QrCodeLoginEvents.DONE:
            cred = info["qr"].get_credential()
            cookie_string = _cookie_from_cred(cred)
            info["cookie_string"] = cookie_string
            info["done"] = True
            return jsonify(
                {
                    "ok": True,
                    "status_text": "登录成功",
                    "cookie_string": cookie_string,
                    "done": True,
                    "expired": False,
                }
            )

        expired = event == QrCodeLoginEvents.TIMEOUT
        return jsonify(
            {
                "ok": True,
                "status_text": _event_to_text(event),
                "cookie_string": "",
                "done": False,
                "expired": expired,
            }
        )
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)})


async def _gen_qr() -> QrCodeLogin:
    qr = QrCodeLogin()
    await qr.generate_qrcode()
    return qr


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8501, debug=False)
