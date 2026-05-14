# 使用官方 Python 3.11 的轻量级 Debian 镜像
FROM python:3.11-slim

# 设置工作目录
WORKDIR /app

# 替换 Debian 系统软件源为阿里云国内镜像 (兼容 Bullseye 和 Bookworm 版本)
RUN sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list.d/debian.sources 2>/dev/null || true && \
    sed -i 's/deb.debian.org/mirrors.aliyun.com/g' /etc/apt/sources.list 2>/dev/null || true

# 安装基础编译依赖 (curl_cffi 等底层库在某些架构下可能需要)
RUN apt-get update && \
    apt-get install -y --no-install-recommends gcc python3-dev && \
    rm -rf /var/lib/apt/lists/*

# 设置 Python PIP 源为阿里云国内镜像，并关闭版本更新提示
RUN pip config set global.index-url https://mirrors.aliyun.com/pypi/simple/ && \
    pip config set global.disable-pip-version-check true

# 复制依赖文件并安装
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制项目所有代码文件到工作目录
COPY . .

# 声明服务运行的端口
EXPOSE 18000

# 启动命令
CMD ["python", "main.py"]