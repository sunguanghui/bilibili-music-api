# Bilibili Music API (B站音乐检索与解析服务)

这是一个基于 FastAPI 和 `bilibili-api-python` 构建的轻量级 HTTP 音乐接口服务。它可以突破 B 站的 403 防盗链限制，直接为前端或第三方播放器提供可用的高音质媒体流直链。

## ✨ 核心特性

* **突破防盗链**：内置流媒体代理转发（`/music/proxy`），无需前端配置 Referer 即可直接在浏览器或 H5 播放器中发声。
* **支持进度条拖拽 (Seeking)**：代理接口完整透传 `Range` 请求头，支持 HTTP 206 Partial Content 分片传输，实现音频的秒级快进快退。
* **极强防风控机制**：
  * 底层采用 `curl_cffi` 库，深度伪装为 `Chrome 116` 浏览器原生 TLS 指纹。
  * 已移除旧版的强制请求延迟以大幅提升响应速度，配合底层指纹伪装实现安全且高效的流媒体获取。
* **智能 Cookie 解析**：支持自动识别并加载同级目录下的 Netscape 格式 `cookies.txt` 文件，自动提取高权限鉴权凭证（SESSDATA / bili_jct / buvid3）。
* **完美适配内网穿透**：已开启 `proxy_headers`，完美兼容 Cloudflare Tunnel、Nginx 等反向代理，自动识别并返回正确的 `https` 协议链接，拒绝 Mixed Content 混合内容报错。

---

## 🚀 快速部署 (Docker Compose)

本项目推荐使用 Docker 进行一键部署，已内置阿里云镜像源优化，完美兼容 ARM64 (如 NanoPi) 及 x86 架构。

### 1. 准备目录结构

在服务器上创建一个目录（例如 `/opt/bilibili-music`），确保目录下包含以下四个文件：

* `main.py` （核心代码）
* `requirements.txt` （依赖清单）
* `Dockerfile` （镜像构建脚本）
* `docker-compose.yml` （容器编排配置）

### 2. 配置 B 站 Cookie (强烈推荐)

为了获取高音质音频并防止 IP 被风控拉黑，建议配置你的专属 Cookie。

1. 在电脑浏览器登录 [Bilibili](https://www.bilibili.com/)。
2. 安装浏览器插件 **Get cookies.txt LOCALLY**。
3. 点击插件，选择导出格式为 `NetScape`，点击 Export 导出。
4. 将导出的文件重命名为 **`www.bilibili.com_cookies.txt`**。
5. 将该文件上传到服务器的项目根目录（与 `main.py` 同级）。

> **⚠️ 注意：** 在首次执行 Docker 启动命令前，**必须确保该文件已存在于物理硬盘上**。如果文件不存在，Docker 会误将其挂载为一个同名空文件夹，导致程序报错 `Is a directory`。

### 3. 启动服务

在项目目录下执行以下命令：

```bash
docker compose up -d --build

```

查看运行日志以确认服务和 Cookie 加载状态：

```bash
docker compose logs -f

```

看到 `✅ 成功从 cookie 文件提取鉴权信息 (SESSDATA 已加载)` 即代表运行完美。

---

## 📚 API 接口文档

### 1. 歌曲搜索接口

提供基于关键字的综合搜索，默认返回前 **10** 条相关结果。

* **请求路径：** `/music/search`
* **请求方法：** `GET`
* **参数：**
* `keyword` (String，必填): 搜索关键字，例如 `周杰伦 听妈妈的话`。



**请求示例：**

```http
GET https://你的域名或IP:18000/music/search?keyword=周杰伦

```

**返回格式示例：**

```json
{
    "count": 10,
    "musicinfo": [
        {
            "id": "BV1wJ411e7oK",
            "title": "【4K30FPS修复】周杰伦 - 听妈妈的话 MV修复版",
            "duration": 265,
            "album": "Bilibili",
            "artist": "zyl2012_音乐无限",
            "url": "https://你的域名/music/proxy?target=https%3A%2F%2Fxy113x...mcdn.bilivideo.cn..."
        }
    ]
}

```

### 2. 流媒体代理接口 (内部调用)

用于突破 B 站防盗链并支持媒体流分片传输。前端**不需要**主动请求此接口，直接将搜索接口返回的 `url` 字段赋值给播放器即可。

* **请求路径：** `/music/proxy`
* **说明：** 接收 B 站原始 CDN 媒体流地址，并在检测到前端发起 `Range` 请求时，透传范围参数请求 B 站，返回 206 状态码和对应片段的 `audio/mpeg` 流。

---

## 💻 客户端集成示例 (HTML5)

由于接口已经处理了所有复杂的反爬、防盗链以及分段传输逻辑，在前端调用变得极其简单。播放器支持随意拖动进度条。

```html
<!DOCTYPE html>
<html lang="zh">
<head>
    <meta charset="UTF-8">
    <title>私人音乐播放器</title>
</head>
<body>
    <input type="text" id="searchInput" placeholder="输入想听的歌名...">
    <button onclick="searchMusic()">搜索</button>
    
    <audio id="player" controls autoplay style="margin-top: 20px;"></audio>

    <script>
        async function searchMusic() {
            const keyword = document.getElementById('searchInput').value;
            // 替换为你的真实域名
            const response = await fetch(`https://bilibili.gptclub.top/music/search?keyword=${encodeURIComponent(keyword)}`);
            const data = await response.json();
            
            if (data.count > 0) {
                // 直接取出第一首歌的 url 喂给播放器，就能直接出声！
                const firstSongUrl = data.musicinfo[0].url;
                document.getElementById('player').src = firstSongUrl;
                console.log(`正在播放: ${data.musicinfo[0].title}`);
            } else {
                alert("没有找到相关歌曲");
            }
        }
    </script>
</body>
</html>

```

---

## ❓ 常见问题排查 (FAQ)

**Q: 接口突然报错返回 500 怎么办？**
A: 大概率是 Cookie 失效或当前 IP 遭到临时风控。

1. 请重新从浏览器导出最新的 `www.bilibili.com_cookies.txt` 覆盖旧文件。
2. 执行 `docker compose restart` 重启服务。
3. 如果依然报错，可能是服务器 IP 被暂时拉黑，通常静置几小时后会自动解除。

**Q: 如何修改每次返回的歌曲数量？**
A: 修改 `main.py` 中 `items = search_result.get("result", [])[:10]` 这一行，将 `10` 改为你想要的数字即可（建议不超过 15，以免触发高频拦截）。

**Q: 如何更换 Cookie 文件而不用重新构建镜像？**
A: Docker Compose 已经配置了 Volume 映射，你只需要通过 SFTP 或 SSH 将新的 `www.bilibili.com_cookies.txt` 替换掉物理机上的旧文件，然后输入 `docker compose restart` 重启容器即可瞬间生效。
