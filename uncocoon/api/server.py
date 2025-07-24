# smartbrief/api/server.py
from fastapi import BackgroundTasks, FastAPI
from pydantic import BaseModel, Field

# 修正：导入正确的 Agent 类
from uncocoon.core import SmartBriefCore

# 创建 FastAPI 应用实例
app = FastAPI(
    title="Uncocoon API",
    description="用于与 Uncocoon 系统交互的 API，提供报告生成、状态查询等功能。",
    version="0.1.0",
)

# 在应用启动时，创建一个 SmartBriefCore 单例
# 这确保了整个应用生命周期中只有一个核心业务逻辑实例，避免了重复加载模型等昂贵操作
core_agent = SmartBriefCore()


class ReportRequest(BaseModel):
    """
    报告生成请求的数据模型。
    使用 Pydantic 模型可以获得自动的数据校验和 API 文档生成。
    """

    topic: str = Field(
        ...,
        description="需要生成报告的主题或关键词。",
        example="人工智能在医疗领域的最新进展",
    )


@app.get("/health", tags=["General"])
async def health_check():
    """
    健康检查端点，用于验证服务是否正常运行。
    """
    return {"status": "ok"}


@app.post("/api/v1/report", tags=["Report Generation"])
async def generate_report(request: ReportRequest, background_tasks: BackgroundTasks):
    """
    接收报告生成请求，并将其放入后台任务处理。

    - **请求体**: 需要提供一个 `topic` 字段。
    - **响应**: 立即返回一个确认信息，表明任务已开始。
    - **后台处理**: 真正的报告生成将在后台异步执行，不会阻塞 API。
    """
    # 设计意图：调用一个专门用于按需生成报告的 Agent 方法。
    # 这个方法 `generate_report_for_topic` 现在已经存在。
    background_tasks.add_task(core_agent.generate_report_for_topic, request.topic)

    return {"message": "报告生成任务已在后台启动", "topic": request.topic}


# 在这里，我们将逐步添加更多的 API 端点
# 例如: /api/v1/status 等
