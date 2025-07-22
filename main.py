# /Users/carpediem/project/Uncocoon/main.py

import multiprocessing

import uvicorn

from smartbrief.agent import SmartBriefAgent
from smartbrief.api.server import app  # 导入 FastAPI app
from smartbrief.logger_config import logger


def run_agent():
    """运行 SmartBriefAgent 的目标函数。"""
    logger.info("启动 SmartBriefAgent 子进程...")
    agent = SmartBriefAgent()
    agent.run()


if __name__ == "__main__":
    # 1. 创建并启动 Agent 子进程
    logger.info("主进程：准备启动 Agent 子进程...")
    agent_process = multiprocessing.Process(target=run_agent)
    agent_process.start()
    logger.info(f"主进程：Agent 子进程已启动，PID: {agent_process.pid}")

    # 2. 在主进程中启动 FastAPI 服务
    #    uvicorn 将监听来自网络的HTTP请求
    logger.info("主进程：准备启动 FastAPI 服务...")
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8000,
    )

    # 等待 Agent 进程结束 (虽然在当前设计中它会一直运行)
    agent_process.join()
