#!/usr/bin/env python3
# start_web.py

import os
import sys

# --- 配置 ---
HOST = "0.0.0.0"
PORT = 8000
APP_MODULE = "uncocoon.api.server:app"

# --- 构建命令 ---
# 使用 sys.executable 来确保我们用的是当前激活的Python环境的解释器，
# 这使得脚本与具体的环境管理工具（conda, venv, pyenv等）解耦。
python_executable = sys.executable
command_parts = [
    python_executable,
    "-u",
    "-m",
    "uvicorn",
    APP_MODULE,
    f"--host={HOST}",
    f"--port={PORT}",
    "--reload",
]
command = " ".join(command_parts)

# --- 打印信息并执行 ---
print("--- 准备启动 Uncocoon Web 服务 (API + 前端) ---")
print(f"将使用当前激活的Python解释器: {python_executable}")
print(f"执行命令: > {command}")
print("\n您很快就可以通过 http://localhost:8000 访问应用。")
print("按 Ctrl+C 停止服务。")
print("-" * 50)

# 执行命令
os.system(command)
