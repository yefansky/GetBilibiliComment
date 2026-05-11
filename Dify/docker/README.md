# Docker 网页 Cookie 提取器

本目录提供一个简单网页（Flask）来获取 B 站 Cookie。

特点：

- 扫码后自动轮询状态
- 登录成功后直接在页面显示 Cookie
- 提供“一键复制 Cookie”按钮
- 不写 txt 文件

## 目录文件

- `Dockerfile`：容器构建文件
- `app.py`：网页服务
- `run_local_check.bat`：Windows 本地启动检查脚本（不走 Docker）

## 一、Docker 运行

在 `Dify/docker` 目录执行：

```bash
docker build -t bili-cookie-web .
docker run --rm -p 8501:8501 bili-cookie-web
```

然后访问：

- [http://localhost:8501](http://localhost:8501)

## 二、页面使用流程

1. 点击“生成二维码”
2. 使用 B 站 App 扫码并确认登录
3. 页面会自动轮询状态
4. 登录成功后页面展示完整 Cookie
5. 点击“一键复制 Cookie”

## 三、本地功能检查（Windows）

双击：

- `docker/run_local_check.bat`

脚本会自动安装依赖并启动本地网页，便于你快速检查是否正常。
