# smartbrief/api/server.py
import os
from contextlib import asynccontextmanager

from fastapi import (
    BackgroundTasks,
    Depends,
    FastAPI,
    Query,
    Request,
)
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from uncocoon.core import SmartBriefCore
from uncocoon.logger_config import logger


# --- Application Lifecycle ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理器。
    在应用启动时，创建一个 SmartBriefCore 单例，并存储在 app.state 中。
    """
    logger.info("应用启动：正在初始化 SmartBriefCore...")
    app.state.core_agent = SmartBriefCore()
    logger.info("SmartBriefCore 初始化完成。")
    yield
    logger.info("应用关闭。")


# --- FastAPI App Instance ---
app = FastAPI(
    title="Uncocoon API",
    description="用于与 Uncocoon 系统交互的 API，提供报告生成、状态查询等功能。",
    version="0.1.0",
    lifespan=lifespan,
)


# --- Dependency Injection ---
def get_core_agent(request: Request) -> SmartBriefCore:
    """
    依赖注入函数，用于获取存储在 app.state 中的 SmartBriefCore 实例。
    """
    return request.app.state.core_agent


# --- Pydantic Models ---
class ReportRequest(BaseModel):
    """
    报告生成请求的数据模型。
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
async def generate_report(
    request: ReportRequest,
    background_tasks: BackgroundTasks,
    core_agent: SmartBriefCore = Depends(get_core_agent),
):
    """
    接收【按需专题报告】生成请求，并将其放入后台任务处理。
    """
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
    core_agent: SmartBriefCore = Depends(get_core_agent),
):
    """
    获取所有已存储的【定时宏观简报】。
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
    core_agent: SmartBriefCore = Depends(get_core_agent),
):
    """
    获取当前热门行业趋势。
    """
    trends = core_agent.db.get_trend_scores(sort_by=sort_by, limit=limit)
    return trends


# --- Frontend Serving ---
static_dir = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "static")
)

app.mount("/static", StaticFiles(directory=static_dir), name="static")


@app.get("/", include_in_schema=False)
async def read_index():
    """
    提供前端主页。
    """
    return FileResponse(os.path.join(static_dir, "index.html"))
