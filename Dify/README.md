# Dify 目录说明

本目录只保留两类内容：**本地登录拿 Cookie**，以及 **给 Dify 粘贴用的节点代码**。

---

## 一、本地：登录并保存 Cookie

| 文件 | 说明 |
|------|------|
| **`cookie_getter.py`** | 图形界面：扫码 / 账号密码 / 手机短信登录，成功后将 Cookie 写入 txt。 |
| **`docker/app.py`** | 网页版（Flask）：适合 Docker 部署给他人自助提取 Cookie。 |
| **`login.bat`** | Windows 下双击启动 `cookie_getter.py`。 |
| **`requirements.txt`** | 依赖（本地安装与 Dify 节点共用同一套）。 |

```bash
pip install -r requirements.txt
python cookie_getter.py
```

或双击 **`login.bat`**。把生成的 Cookie 文本（或 `SESSDATA` 等）复制到 Dify 的变量里即可。

---

## 二、Docker 网页提取 Cookie（推荐分发方式）

在 `Dify/docker` 目录下执行：

```bash
docker build -t bili-cookie-web .
docker run --rm -p 8501:8501 bili-cookie-web
```

然后打开浏览器访问：

- [http://localhost:8501](http://localhost:8501)

说明：

- 页面会生成 B 站扫码二维码，并自动轮询登录状态。
- 登录成功后 Cookie 直接显示在页面，并支持“一键复制”。
- 不再输出 txt。
- 详细说明见：`docker/README.md`

---

## 三、Dify：代码节点

| 文件 | 说明 |
|------|------|
| **`dify_node.py`** | **整份复制**到 Dify「代码」节点；入口 **`main`** 在文件最上方。 |

在 Dify 中配置依赖（与 `requirements.txt` 一致，至少 `bilibili-api-python`、`aiohttp`），并绑定输入：`url`、`cookie_string`，可选 `sort`。

**不要**把 `cookie_getter.py` / `login.bat` 放进 Dify 运行环境。

---

## 四、文件一览

| 文件 | 用途 |
|------|------|
| `cookie_getter.py` | 仅本地 |
| `docker/app.py` | 本地 + Docker 网页 |
| `login.bat` | 仅本地 |
| `docker/Dockerfile` | Docker 部署网页 Cookie 提取器 |
| `docker/requirements.txt` | Docker 专用依赖文件 |
| `docker/run_local_check.bat` | 本地启动网页做功能自测 |
| `docker/README.md` | Docker 子目录专用说明 |
| `dify_node.py` | 仅粘贴到 Dify |
| `requirements.txt` | 本地 pip + Dify 依赖声明 |
| `README.md` | 本说明 |
