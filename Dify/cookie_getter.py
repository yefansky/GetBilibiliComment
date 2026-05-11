"""
B 站 Cookie 获取器（图形界面）。

直接运行：python cookie_getter.py
支持扫码 / 账号密码 / 手机短信登录，成功后将 Cookie 写入 txt。

依赖见同目录 requirements.txt。
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import threading
import webbrowser
from typing import Optional

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from bilibili_api.login_v2 import (
    LoginCheck,
    PhoneNumber,
    QrCodeLogin,
    QrCodeLoginEvents,
    login_with_password,
    login_with_sms,
    send_sms,
)
from bilibili_api.utils.geetest import Geetest, GeetestType
from bilibili_api.utils.network import Credential

DEFAULT_COOKIE_FILENAME = "bilibili_cookies.txt"


def save_credential_txt(path: str, credential: Credential) -> None:
    cookies = credential.get_cookies()
    lines = [
        "# bilibili cookie — 由 cookie_getter 生成，请勿泄露",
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


try:
    from PIL import Image, ImageTk
except ImportError:
    Image = None  # type: ignore
    ImageTk = None  # type: ignore


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("B 站 Cookie 获取器")
        self.geometry("520x560")
        self.minsize(480, 480)

        default_out = os.environ.get("BILIBILI_COOKIE_OUTPUT") or os.path.join(
            os.getcwd(), DEFAULT_COOKIE_FILENAME
        )
        self._output_path = tk.StringVar(value=os.path.abspath(default_out))
        self._qr_photo: Optional[object] = None
        self._geetest: Optional[Geetest] = None
        self._sms_captcha_key: Optional[str] = None

        self._build()

    def _build(self) -> None:
        top = ttk.Frame(self, padding=8)
        top.pack(fill=tk.X)
        ttk.Label(top, text="Cookie 保存路径：").pack(side=tk.LEFT)
        ent = ttk.Entry(top, textvariable=self._output_path, width=48)
        ent.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        ttk.Button(top, text="浏览…", command=self._browse_out).pack(side=tk.LEFT)

        nb = ttk.Notebook(self)
        nb.pack(fill=tk.BOTH, expand=True, padx=8, pady=4)

        self._tab_qr = ttk.Frame(nb, padding=8)
        self._tab_pw = ttk.Frame(nb, padding=8)
        self._tab_sms = ttk.Frame(nb, padding=8)
        nb.add(self._tab_qr, text="扫码登录")
        nb.add(self._tab_pw, text="账号密码")
        nb.add(self._tab_sms, text="手机短信")

        self._build_tab_qr()
        self._build_tab_pw()
        self._build_tab_sms()

        self._log = tk.Text(self, height=6, wrap=tk.WORD, state=tk.DISABLED)
        self._log.pack(fill=tk.BOTH, expand=False, padx=8, pady=(0, 8))

    def _log_line(self, s: str) -> None:
        self._log.configure(state=tk.NORMAL)
        self._log.insert(tk.END, s + "\n")
        self._log.see(tk.END)
        self._log.configure(state=tk.DISABLED)

    def _browse_out(self) -> None:
        p = filedialog.asksaveasfilename(
            title="保存 Cookie 文件",
            defaultextension=".txt",
            initialfile=DEFAULT_COOKIE_FILENAME,
            filetypes=[("文本", "*.txt"), ("全部", "*.*")],
        )
        if p:
            self._output_path.set(p)

    def _save_cred(self, cred: Credential) -> None:
        path = self._output_path.get().strip()
        if not path:
            messagebox.showerror("错误", "请先设置保存路径")
            return
        save_credential_txt(path, cred)
        self._log_line(f"已保存 Cookie 到：{path}")
        messagebox.showinfo("成功", f"Cookie 已写入：\n{path}")

    def _build_tab_qr(self) -> None:
        f = self._tab_qr
        ttk.Label(
            f,
            text="使用哔哩哔哩手机 App 扫描下方二维码登录（推荐）。",
            wraplength=480,
        ).pack(anchor=tk.W)
        self._qr_label = ttk.Label(f)
        self._qr_label.pack(pady=8)
        self._qr_status = ttk.Label(f, text="点击下方按钮生成二维码")
        self._qr_status.pack()
        ttk.Button(f, text="生成二维码并开始检测", command=self._start_qr).pack(pady=8)

    def _build_tab_pw(self) -> None:
        f = self._tab_pw
        ttk.Label(f, text="手机号或邮箱 + 密码。需先完成极验验证。").pack(anchor=tk.W)
        row = ttk.Frame(f)
        row.pack(fill=tk.X, pady=4)
        ttk.Label(row, text="账号").pack(side=tk.LEFT)
        self._pw_user = ttk.Entry(row, width=40)
        self._pw_user.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        row2 = ttk.Frame(f)
        row2.pack(fill=tk.X, pady=4)
        ttk.Label(row2, text="密码").pack(side=tk.LEFT)
        self._pw_pass = ttk.Entry(row2, width=40, show="*")
        self._pw_pass.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        ttk.Button(f, text="① 打开极验验证页面", command=self._pw_start_gee).pack(pady=4)
        ttk.Button(f, text="② 登录（请先完成极验页面中的验证）", command=self._pw_do_login).pack(pady=4)
        ttk.Label(f, text="若提示需二次验证，将自动用浏览器打开验证页。", foreground="gray").pack(anchor=tk.W)

    def _build_tab_sms(self) -> None:
        f = self._tab_sms
        ttk.Label(f, text="手机号登录：先极验 → 获取短信验证码 → 填写验证码登录。").pack(anchor=tk.W)
        row = ttk.Frame(f)
        row.pack(fill=tk.X, pady=4)
        ttk.Label(row, text="区号").pack(side=tk.LEFT)
        self._sms_cc = ttk.Entry(row, width=8)
        self._sms_cc.insert(0, "+86")
        self._sms_cc.pack(side=tk.LEFT, padx=4)
        ttk.Label(row, text="手机号").pack(side=tk.LEFT)
        self._sms_phone = ttk.Entry(row, width=28)
        self._sms_phone.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)
        ttk.Button(f, text="① 打开极验验证页面", command=self._sms_start_gee).pack(pady=4)
        ttk.Button(f, text="② 发送短信验证码", command=self._sms_send).pack(pady=4)
        row2 = ttk.Frame(f)
        row2.pack(fill=tk.X, pady=4)
        ttk.Label(row2, text="验证码").pack(side=tk.LEFT)
        self._sms_code = ttk.Entry(row2, width=24)
        self._sms_code.pack(side=tk.LEFT, padx=4)
        ttk.Button(f, text="③ 登录并保存 Cookie", command=self._sms_login).pack(pady=4)

    def _start_qr(self) -> None:
        if Image is None or ImageTk is None:
            messagebox.showerror("错误", "需要安装 Pillow：pip install pillow")
            return

        self._qr_status.configure(text="正在获取二维码…")

        def worker():
            async def inner():
                qr = QrCodeLogin()
                await qr.generate_qrcode()
                path = os.path.join(tempfile.gettempdir(), "qrcode.png")
                img = Image.open(path).convert("RGB")
                try:
                    resample = Image.Resampling.LANCZOS
                except AttributeError:
                    resample = Image.LANCZOS
                img = img.resize((220, 220), resample)
                photo = ImageTk.PhotoImage(img)

                def show_img():
                    self._qr_photo = photo
                    self._qr_label.configure(image=photo)
                    self._qr_status.configure(text="请使用 App 扫码；等待登录…")

                self.after(0, show_img)

                while True:
                    await asyncio.sleep(1.2)
                    ev = await qr.check_state()
                    if ev == QrCodeLoginEvents.SCAN:
                        self.after(0, lambda: self._qr_status.configure(text="已扫描，请在手机上确认登录"))
                    elif ev == QrCodeLoginEvents.CONF:
                        self.after(0, lambda: self._qr_status.configure(text="请在手机上确认"))
                    elif ev == QrCodeLoginEvents.TIMEOUT:
                        self.after(0, lambda: self._qr_status.configure(text="二维码已过期，请重新生成"))
                        return
                    elif ev == QrCodeLoginEvents.DONE:
                        cred = qr.get_credential()
                        self.after(0, lambda c=cred: self._done_ok(c))
                        return

            try:
                asyncio.run(inner())
            except Exception as e:
                self.after(0, lambda: self._done_err(e))

        threading.Thread(target=worker, daemon=True).start()

    def _pw_start_gee(self) -> None:
        self._close_geetest()

        def worker():
            async def inner():
                g = Geetest()
                await g.generate_test(GeetestType.LOGIN)
                g.start_geetest_server()
                url = g.get_geetest_server_url()
                self._geetest = g
                webbrowser.open(url)
                self.after(0, lambda: self._log_line(f"极验页面已打开：{url}\n完成后在浏览器完成滑块，再点「登录」。"))

            try:
                asyncio.run(inner())
            except Exception as e:
                self.after(0, lambda: self._done_err(e))

        threading.Thread(target=worker, daemon=True).start()

    def _pw_do_login(self) -> None:
        g = self._geetest
        if not g or not g.has_done():
            messagebox.showwarning("提示", "请先在浏览器完成极验页面中的验证。")
            return
        user = self._pw_user.get().strip()
        pwd = self._pw_pass.get()
        if not user or not pwd:
            messagebox.showwarning("提示", "请填写账号和密码")
            return

        def worker():
            async def inner() -> Optional[Credential]:
                try:
                    res = await login_with_password(user, pwd, g)
                    if isinstance(res, Credential):
                        return res
                    if isinstance(res, LoginCheck):
                        url = getattr(res, "_LoginCheck__url", None)
                        if url:
                            webbrowser.open(url)
                        self.after(
                            0,
                            lambda: messagebox.showinfo(
                                "需额外验证",
                                "账号需要二次验证，已在浏览器打开验证页。\n"
                                "若仍无法获取 Cookie，请改用「扫码登录」。",
                            ),
                        )
                        return None
                    return None
                finally:
                    self._close_geetest()

            try:
                cred = asyncio.run(inner())
                if cred:
                    self.after(0, lambda c=cred: self._done_ok(c))
            except Exception as e:
                self.after(0, lambda err=e: self._done_err(err))

        threading.Thread(target=worker, daemon=True).start()

    def _sms_start_gee(self) -> None:
        self._sms_captcha_key = None
        self._pw_start_gee()

    def _sms_send(self) -> None:
        g = self._geetest
        if not g or not g.has_done():
            messagebox.showwarning("提示", "请先完成极验验证。")
            return
        cc = self._sms_cc.get().strip() or "+86"
        phone = self._sms_phone.get().strip()
        if not phone:
            messagebox.showwarning("提示", "请填写手机号")
            return

        def worker():
            async def inner():
                pn = PhoneNumber(phone, cc)
                return await send_sms(pn, g)

            try:
                key = asyncio.run(inner())
                self._sms_captcha_key = key
                self._close_geetest()
                self.after(0, lambda: self._log_line("短信已发送，请查收并填写验证码。"))
            except Exception as e:
                self.after(0, lambda err=e: self._done_err(err))

        threading.Thread(target=worker, daemon=True).start()

    def _sms_login(self) -> None:
        if not self._sms_captcha_key:
            messagebox.showwarning("提示", "请先发送短信验证码")
            return
        cc = self._sms_cc.get().strip() or "+86"
        phone = self._sms_phone.get().strip()
        code = self._sms_code.get().strip()
        if not phone or not code:
            messagebox.showwarning("提示", "请填写手机号与短信验证码")
            return

        def worker():
            async def inner():
                pn = PhoneNumber(phone, cc)
                return await login_with_sms(pn, code, self._sms_captcha_key)

            try:
                res = asyncio.run(inner())
                if isinstance(res, Credential):
                    self.after(0, lambda: self._done_ok(res))
                elif isinstance(res, LoginCheck):
                    url = getattr(res, "_LoginCheck__url", None)
                    if url:
                        webbrowser.open(url)
                    self.after(
                        0,
                        lambda: messagebox.showinfo(
                            "需额外验证",
                            "需要额外验证，已尝试打开浏览器。\n若无法继续，请使用「扫码登录」。",
                        ),
                    )
            except Exception as e:
                self.after(0, lambda: self._done_err(e))

        threading.Thread(target=worker, daemon=True).start()

    def _close_geetest(self) -> None:
        g = self._geetest
        if g and g.thread:
            try:
                g.close_geetest_server()
            except Exception:
                pass
        self._geetest = None

    def _done_ok(self, cred: Credential) -> None:
        self._log_line("登录成功。")
        self._save_cred(cred)

    def _done_err(self, e: BaseException) -> None:
        self._log_line(f"错误：{e}")
        messagebox.showerror("失败", str(e))


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8")
        except (OSError, ValueError):
            pass
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
