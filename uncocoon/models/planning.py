"""
定义与 Agent 规划（Planning）相关的数据模型。
"""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class TaskType(str, Enum):
    """
    定义了规划中所有可能的任务类型。
    使用枚举可以提高代码的健壮性和可读性。
    """

    KNOWLEDGE_BASE_SEARCH = "knowledge_base_search"
    WEB_SEARCH = "web_search"
    GAP_ANALYSIS = "gap_analysis"
    FOCUSED_REPORT = "focused_report"
    SYNTHESIZE_REPORT = "synthesize_report"
    COMPREHENSIVE_REPORT = "comprehensive_report"  # 新增：代表一个需要分解的、复杂的报告生成任务


class PlanningItem(BaseModel):
    """
    代表规划中的一个具体任务项。
    """

    id: str
    task_type: TaskType
    assign_agent: str
    description: str
    done: bool = False
    result_summary: str = ""
    history: List[str] = Field(default_factory=list)


class Planning(BaseModel):
    """
    代表整个任务规划，包含多个任务项。
    """

    root_task: str
    items: List[PlanningItem] = Field(default_factory=list)
    is_denied: bool = False

    def get_item(self, task_id: str) -> Optional[PlanningItem]:
        """根据ID获取一个任务项。"""
        for item in self.items:
            if item.id == task_id:
                return item
        return None

    def update_item(self, task_id: str, updated_item: PlanningItem) -> None:
        """更新一个任务项。"""
        for i, item in enumerate(self.items):
            if item.id == task_id:
                self.items[i] = updated_item
                break

    def delete_item(self, task_id: str) -> None:
        """删除一个任务项。"""
        self.items = [item for item in self.items if item.id != task_id]

    def get_todos(self) -> List[PlanningItem]:
        """获取所有未完成的任务项。"""
        return [item for item in self.items if not item.done]

    def get_next_todo(self) -> Optional[PlanningItem]:
        """获取下一个要执行的未完成任务。"""
        todos = self.get_todos()
        return todos[0] if todos else None

    def to_dashboard(self) -> str:
        """将规划转换为用于提示词的仪表盘格式。"""
        lines = []
        for item in self.items:
            status = "[完成]" if item.done else "[待办]"
            lines.append(
                f"{status} {item.id}: {item.description} (分配给: {item.assign_agent}, 类型: {item.task_type.value})"
            )
            if item.result_summary:
                lines.append(f"  - 上一步结果: {item.result_summary}")
        return "\n".join(lines)

    def to_markdown_str(self) -> str:
        """将规划转换为 Markdown 格式的字符串。"""
        lines = [f"**总任务**: {self.root_task}\n"]
        for item in self.items:
            status = "✅" if item.done else "- [ ]"
            line_prefix = f"{status} **任务 {item.id} (分配给: {item.assign_agent}, 类型: {item.task_type.value})**"
            line = f"{line_prefix}: {item.description}"
            lines.append(line)
            if item.result_summary:
                lines.append(f"  - **结果**: {item.result_summary}")
        return "\n".join(lines)
