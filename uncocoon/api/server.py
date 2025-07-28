# smartbrief/api/server.py
import os

from fastapi import BackgroundTasks, FastAPI, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

# 修正：导入正确的 Agent 类
from uncocoon.core import SmartBriefCore
from uncocoon.logger_config import logger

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


# --- API Endpoints ---


@app.get("/health", tags=["General"])
async def health_check():
    """
    健康检查端点，用于验证服务是否正常运行。
    """
    return {"status": "ok"}


@app.post("/api/v1/reports", tags=["Report Generation"])
async def generate_report(request: ReportRequest, background_tasks: BackgroundTasks):
    """
    接收【按需专题报告】生成请求，并将其放入后台任务处理。

    - **请求体**: 需要提供一个 `topic` 字段。
    - **响应**: 立即返回一个确认信息，表明任务已开始。
    - **后台处理**: 真正的报告生成将在后台异步执行，不会阻塞 API。
    """
    # 结构化日志：记录关键业务事件的启动。
    # 我们将 topic 作为独立的字段记录，便于后续的查询和分析。
    # 例如，我们可以轻松统计出哪些主题被查询得最多。
    logger.info("专题报告生成任务已启动", topic=request.topic)

    background_tasks.add_task(core_agent.generate_report_for_topic, request.topic)
    return {"message": "报告生成任务已在后台启动", "topic": request.topic}


@app.get("/api/v1/briefings", tags=["Briefing Retrieval"])
async def get_all_briefings(
    sort_by: str = Query(
        "generation_date",
        description="排序字段",
        enum=["generation_date", "importance_score"],
    ),
    order: str = Query("desc", description="排序顺序", enum=["asc", "desc"]),
    limit: int = Query(60, description="返回结果的最大数量", ge=1, le=100),
):
    """
    获取所有已存储的【定时宏观简报】。

    该端点主要为前端服务，用于展示历史简报列表。
    数据从 LanceDB 的 `briefings` 表中获取。
    """
    ascending = order == "asc"
    briefings = core_agent.vector_store.list_all_briefings(
        sort_by=sort_by, ascending=ascending, limit=limit
    )
    return briefings


@app.get("/api/v1/trends", tags=["Trend Analysis"])
async def get_current_trends(
    sort_by: str = Query(
        "score",
        description="排序字段，'score' 或 'last_updated'",
        enum=["score", "last_updated"],
    ),
    limit: int = Query(20, description="返回结果的最大数量", ge=1, le=50),
):
    """
    获取当前热门行业趋势。

    该端点从数据库中查询行业趋势分数，并支持排序和限制返回数量。
    """
    trends = core_agent.db.get_trend_scores(sort_by=sort_by, limit=limit)
    return trends


# --- Frontend Serving ---

# 动态计算 static 目录的绝对路径，确保无论从哪里启动服务器都能找到它
static_dir = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "static")
)

# 使用绝对路径挂载
app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/", include_in_schema=False)
async def read_index():
    """
    提供前端主页。
    """
    # 使用绝对路径返回 index.html
    return FileResponse(os.path.join(static_dir, "index.html"))
