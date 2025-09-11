"""
定义所有 Worker Agent 的基类。
"""

from uncocoon.agents.base_agent import Agent


class Worker(Agent):
    """
    Worker Agent 的基类。

    Worker 是在 Supervisor 的指导下执行具体任务的 Agent。
    它继承了 Agent 的所有基本属性和方法。
    我们可以在这里为所有 Worker 添加通用的能力或属性。
    """

    pass
