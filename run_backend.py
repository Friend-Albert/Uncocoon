import multiprocessing
import traceback

from uncocoon.agent import SmartBriefScheduler
from uncocoon.logger_config import logger
from uncocoon.services.notifier import Notifier


def run_agent():
    """运行 SmartBriefScheduler 的目标函数。"""
    logger.info("启动 SmartBriefScheduler 进程...")
    agent = SmartBriefScheduler()
    try:
        agent.run()
    except Exception as e:
        # 兜底捕获崩溃前的异常，发送飞书告警后再抛出
        detail = "".join(traceback.format_exception(type(e), e, e.__traceback__)).strip()
        Notifier().send_alert("SmartBrief Agent 异常退出", detail)
        logger.critical(f"Agent 进程异常退出: {detail}", exc_info=True)
        raise


if __name__ == "__main__":
    # 为确保在不同操作系统上行为一致，尤其是在macOS和Windows上，
    # 推荐使用 'spawn' 或 'forkserver' 启动方法。
    # 'spawn' 会创建一个全新的Python解释器进程，避免了父进程状态的继承，更安全稳定。
    multiprocessing.set_start_method("spawn", force=True)

    logger.info("主进程：准备启动 Agent 进程...")
    agent_process = multiprocessing.Process(target=run_agent)
    agent_process.start()
    logger.info(f"主进程：Agent 进程已启动，PID: {agent_process.pid}")

    agent_process.join()
    if agent_process.exitcode != 0:
        msg = f"Agent 进程异常退出，exitcode={agent_process.exitcode}"
        Notifier().send_alert("SmartBrief 主进程检测到异常", msg)
        logger.critical(msg)
    else:
        logger.info("主进程：Agent 进程已结束。")
