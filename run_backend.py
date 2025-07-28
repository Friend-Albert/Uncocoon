# /Users/carpediem/project/Uncocoon/main.py

import multiprocessing

from uncocoon.agent import SmartBriefScheduler
from uncocoon.logger_config import logger


def run_agent():
    """运行 SmartBriefScheduler 的目标函数。"""
    logger.info("启动 SmartBriefScheduler 进程...")
    agent = SmartBriefScheduler()
    agent.run()


if __name__ == "__main__":
    # 为确保在不同操作系统上行为一致，尤其是在macOS和Windows上，
    # 推荐使用 'spawn' 或 'forkserver' 启动方法。
    # 'spawn' 会创建一个全新的Python解释器进程，避免了父进程状态的继承，更安全稳定。
    multiprocessing.set_start_method("spawn", force=True)

    logger.info("主进程：准备启动 Agent 进程...")
    agent_process = multiprocessing.Process(target=run_agent)
    agent_process.start()
    logger.info(f"主进程：Agent 进程已启动，PID: {agent_process.pid}")

    # 主进程现在可以等待子进程结束，或者执行其他监控任务。
    # 在当前设计中，Agent会一直运行，所以join()会一直阻塞。
    agent_process.join()
    logger.info("主进程：Agent 进程已结束。")
