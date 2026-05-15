import os
import re
import urllib.parse
import traceback
from contextlib import asynccontextmanager
from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, StreamingResponse
import uvicorn
from uvicorn.config import LOGGING_CONFIG
import httpx

# B 站 API 导入
from bilibili_api import search, video, Credential, select_client, request_settings

# ==========================================
# 🚀 核心防风控配置：切换底层请求库并伪装浏览器指纹
# ==========================================
select_client("curl_cffi") 
request_settings.set("impersonate", "chrome116")

# ==========================================
# 全局变量和初始化
# ==========================================
http_client = httpx.AsyncClient()
COOKIE_FILE = "www.bilibili.com_cookies.txt"

def load_bilibili_credentials():
    """解析 NetScape 格式的 cookie 文件，提取 B 站所需凭证"""
    if not os.path.exists(COOKIE_FILE):
        print(f"ℹ️ 未检测到 {COOKIE_FILE}，将以游客身份运行。")
        return None

    sessdata = ""
    bili_jct = ""
    buvid3 = ""

    try:
        # 防止 Docker 误将空文件挂载为文件夹
        if os.path.isdir(COOKIE_FILE):
            print(f"❌ {COOKIE_FILE} 是一个目录，请删除它并创建一个真实的文件！")
            return None

        with open(COOKIE_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                if line.startswith('# ') or not line.strip():
                    continue
                
                parts = line.strip().split('\t')
                if len(parts) >= 7:
                    domain = parts[0]
                    name = parts[5]
                    value = parts[6]

                    if 'bilibili.com' in domain:
                        if name == 'SESSDATA':
                            sessdata = value
                        elif name == 'bili_jct':
                            bili_jct = value
                        elif name == 'buvid3':
                            buvid3 = value

        if sessdata:
            print("✅ 成功从 cookie 文件提取鉴权信息 (SESSDATA 已加载)。")
            return Credential(sessdata=sessdata, bili_jct=bili_jct, buvid3=buvid3)
        else:
            print(f"⚠️ 找到了 {COOKIE_FILE}，但里面没有有效的 SESSDATA，将以游客身份运行。")
            return None

    except Exception as e:
        print(f"❌ 读取 {COOKIE_FILE} 失败: {str(e)}，将以游客身份运行。")
        return None

# 初始化鉴权凭证
global_credential = load_bilibili_credentials()

# ==========================================
# FastAPI 生命周期管理
# ==========================================
@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    await http_client.aclose()

app = FastAPI(title="Bilibili Music Search API", lifespan=lifespan)

# ==========================================
# 辅助函数
# ==========================================
def parse_duration(duration_str: str) -> int:
    if not duration_str: return 0
    parts = duration_str.split(':')
    try:
        if len(parts) == 2: return int(parts[0]) * 60 + int(parts[1])
        elif len(parts) == 3: return int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2])
    except ValueError:
        return 0
    return 0

def clean_title(title: str) -> str:
    cleaner = re.compile('<.*?>')
    return re.sub(cleaner, '', title)

# ==========================================
# 1. 搜索接口 (默认返回 10 条记录)
# ==========================================
@app.get("/music/search")
async def search_music(request: Request, keyword: str = Query(..., description="搜索关键字")):
    try:
        base_url = str(request.base_url).rstrip("/")
        
        search_result = await search.search_by_type(
            keyword=keyword,
            search_type=search.SearchObjectType.VIDEO,
            order_type=search.OrderVideo.TOTALRANK
        )
        
        items = search_result.get("result", [])[:10]
        music_list = []
        
        for item in items:
            bvid = item.get("bvid")
            if not bvid: continue
                
            title = clean_title(item.get("title", ""))
            author = item.get("author", "未知")
            duration_sec = parse_duration(item.get("duration", "00:00"))
            
            v = video.Video(bvid=bvid, credential=global_credential)
            dl_info = await v.get_download_url(page_index=0)
            
            raw_play_url = ""
            if "dash" in dl_info and dl_info["dash"].get("audio"):
                raw_play_url = dl_info["dash"]["audio"][0]["base_url"]
            elif "durl" in dl_info:
                raw_play_url = dl_info["durl"][0]["url"]

            proxy_url = ""
            if raw_play_url:
                encoded_target = urllib.parse.quote(raw_play_url, safe="")
                proxy_url = f"{base_url}/music/proxy?target={encoded_target}"

            music_list.append({
                "id": bvid,
                "title": title,
                "duration": duration_sec,
                "album": "Bilibili",
                "artist": author,
                "url": proxy_url
            })

        return {"count": len(music_list), "musicinfo": music_list}

    except Exception as e:
        print("\n❌ ================= 发生严重错误 ================= ❌")
        traceback.print_exc()
        print("❌ ================================================== ❌\n")
        return JSONResponse(status_code=500, content={"count": 0, "musicinfo": [], "error": str(e)})

# ==========================================
# 2. 代理转发接口 (支持 Range 与强制网页播放)
# ==========================================
@app.get("/music/proxy")
async def proxy_audio(request: Request, target: str = Query(...)):
    # 构造基础的防盗链请求头
    req_headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Referer": "https://www.bilibili.com" 
    }

    # 透传 Range 请求头（支持拖拽进度条）
    range_header = request.headers.get("Range")
    if range_header:
        req_headers["Range"] = range_header

    # 发起请求，开启流式读取
    req = http_client.build_request("GET", target, headers=req_headers)
    r = await http_client.send(req, stream=True)

    # 提取关键长度头，但不直接使用 B 站的 Content-Type（防下载）
    resp_headers = {}
    for key in ["Accept-Ranges", "Content-Range", "Content-Length"]:
        if key.lower() in r.headers:
            resp_headers[key] = r.headers[key.lower()]

    # 【修复下载变播放】：强行指明这是一个可以在浏览器内联播放的 MP4 音频流
    resp_headers["Content-Type"] = "audio/mp4"
    resp_headers["Content-Disposition"] = "inline; filename=\"audio.mp4\""

    # 安全的流式生成器
    async def stream_generator():
        try:
            async for chunk in r.aiter_bytes():
                yield chunk
        finally:
            await r.aclose()

    # 返回给前端：透传 B 站的状态码（如 206），并强制使用内联媒体类型
    return StreamingResponse(
        stream_generator(), 
        status_code=r.status_code, 
        headers=resp_headers,
        media_type="audio/mp4"
    )

if __name__ == "__main__":
    # 【修复日志】：提取默认配置，注入本地时间戳格式
    log_config = LOGGING_CONFIG
    log_config["formatters"]["access"]["fmt"] = "[%(asctime)s] %(levelprefix)s %(client_addr)s - \"%(request_line)s\" %(status_code)s"
    log_config["formatters"]["default"]["fmt"] = "[%(asctime)s] %(levelprefix)s %(message)s"
    log_config["formatters"]["access"]["datefmt"] = "%Y-%m-%d %H:%M:%S"
    log_config["formatters"]["default"]["datefmt"] = "%Y-%m-%d %H:%M:%S"

    # 启动应用
    uvicorn.run(
        "main:app", 
        host="0.0.0.0", 
        port=18000, 
        reload=False,
        proxy_headers=True,      
        forwarded_allow_ips="*",
        log_config=log_config
    )
