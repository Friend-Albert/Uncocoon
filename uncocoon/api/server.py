# smartbrief/api/server.py
import asyncio
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from pydantic import BaseModel, Field
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from uncocoon.api.core import APICore
from uncocoon.logger_config import logger
from uncocoon.memory.store import MemoryStore
from uncocoon.metrics import metrics

# --- Rate Limiter Initialization ---
limiter = Limiter(key_func=get_remote_address)


# --- Application Lifecycle ---
@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("应用启动：正在初始化 APICore...")
    app.state.core_agent = APICore()
    logger.info("APICore 初始化完成。")
    yield
    logger.info("应用关闭。")


# --- FastAPI App Instance ---
app = FastAPI(
    title="Uncocoon API",
    description="用于与 Uncocoon 系统交互的 API，提供报告生成、状态查询等功能。",
    version="0.2.0",
    lifespan=lifespan,
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


# --- Dependency Injection ---
def get_core_agent(request: Request) -> APICore:
    return request.app.state.core_agent


@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    start_ts = time.perf_counter()
    status_code = 500
    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    finally:
        duration_ms = (time.perf_counter() - start_ts) * 1000
        route = request.scope.get("route")
        path_template = getattr(route, "path", request.url.path)
        metrics.record_api_request(path_template, request.method, status_code, duration_ms)


# --- Pydantic Models ---
class ReportRequest(BaseModel):
    topic: str = Field(
        ...,
        description="需要生成报告的、经过前端拼接的完整主题。",
        json_schema_extra={"example": "关于人工智能在医疗领域的应用与发展"},
    )


class TopicSearchRequest(BaseModel):
    topic: str


class ReportResponse(BaseModel):
    """
    分析报告的响应模型，仅包含主题和内容。
    """

    topic: str
    report_content: str


# --- API Endpoints ---
@app.get("/health", tags=["General"])
async def health_check():
    return {"status": "ok"}


@app.post("/api/v1/reports", tags=["Report Generation"])
@limiter.limit("5/hour")
async def generate_report(
    request: Request,  # FastAPI will pass the request object
    report_req: ReportRequest,
    core_agent: APICore = Depends(get_core_agent),
):
    """
    接收【按需专题报告】生成请求，并将其放入后台任务处理。
    在生成新报告前，会检查24小时内是否已存在相同主题的报告。
    此接口受速率限制保护。
    """
    # 检查近期是否已存在相同主题的报告
    recent_report = core_agent.check_for_recent_report(report_req.topic)
    if recent_report:
        logger.info(f"找到近期已存在的报告，主题: {report_req.topic}")
        return {
            "message": "找到一份近期已生成的报告，将直接返回。",
            "existing_report_id": recent_report["id"],
        }

    logger.info("未找到近期报告，开始新的生成任务。主题: %s", report_req.topic)
    asyncio.create_task(core_agent.generate_report_for_topic(report_req.topic))
    return {"message": "报告生成任务已在后台启动", "topic": report_req.topic}


@app.get("/api/v1/reports/latest", tags=["Report Retrieval"], response_model=ReportResponse)
async def get_latest_report(core_agent: APICore = Depends(get_core_agent)):
    """
    获取最新的一份分析报告。
    """
    report = core_agent.get_latest_report()
    if not report:
        raise HTTPException(status_code=404, detail="No reports found")
    return report


@app.get(
    "/api/v1/reports/{report_id}",
    tags=["Report Retrieval"],
    response_model=ReportResponse,
)
async def get_report_by_id(report_id: int, core_agent: APICore = Depends(get_core_agent)):
    """
    根据ID获取指定的分析报告。
    """
    report = core_agent.get_report_by_id(report_id)
    if not report:
        raise HTTPException(status_code=404, detail=f"Report with id {report_id} not found")
    return report


@app.post(
    "/api/v1/reports/search",
    tags=["Report Retrieval"],
    response_model=ReportResponse,
)
async def search_report_by_topic(
    search_req: TopicSearchRequest,
    core_agent: APICore = Depends(get_core_agent),
):
    """
    根据其精确主题搜索最新的报告（使用POST以支持长主题）。
    """
    report = core_agent.get_report_by_topic(search_req.topic)
    if not report:
        raise HTTPException(status_code=404, detail=f"Report with topic '{search_req.topic}' not found")
    return report


@app.get("/api/v1/briefings", tags=["Briefing Retrieval"])
async def get_all_briefings(
    sort_by: str = Query(
        "generation_date",
        description="排序字段",
        enum=["generation_date", "importance_score"],
    ),
    order: str = Query("desc", description="排序顺序", enum=["asc", "desc"]),
    limit: int = Query(60, description="返回结果的最大数量", ge=1, le=100),
    core_agent: APICore = Depends(get_core_agent),
):
    """
    获取所有已存储的【定时宏观简报】。
    """
    ascending = order == "asc"
    if core_agent.vector_store is None:
        raise HTTPException(status_code=503, detail="Vector store is not available")
    briefings = core_agent.vector_store.list_all_briefings(sort_by=sort_by, ascending=ascending, limit=limit)
    return briefings


@app.get("/api/v1/trends", tags=["Trend Analysis"])
async def get_current_trends(
    sort_by: str = Query(
        "score",
        description="排序字段，'score' 或 'last_updated'",
        enum=["score", "last_updated"],
    ),
    limit: int = Query(20, description="返回结果的最大数量", ge=1, le=50),
    core_agent: APICore = Depends(get_core_agent),
):
    """
    获取当前热门行业趋势。
    """
    # 使用趋势仓储获取趋势数据
    trends_list = core_agent.trend_repo.get_all_trends(sort_by=sort_by, limit=limit)
    # 转换为API期望的格式
    trends = [
        {
            "name": trend.name,
            "score": trend.score,
            "last_updated": trend.last_updated.isoformat() if trend.last_updated else None,
        }
        for trend in trends_list
    ]
    return trends


@app.get("/api/v1/high_importance_news", tags=["News Retrieval"])
async def get_high_importance_news(
    n: int = Query(10, description="要返回的高重要性新闻数量", ge=1, le=50),
    core_agent: APICore = Depends(get_core_agent),
):
    """
    获取最近n条重要性为高的新闻的标题、发布时间、链接和摘要。
    """
    news = core_agent.get_high_importance_news(n=n)
    return news


@app.get("/metrics-lite", tags=["Monitoring"])
async def metrics_lite():
    """
    返回轻量级的性能指标快照（JSON），无需额外监控进程。
    """
    try:
        store = MemoryStore()
        records = store.get_active_entries(levels=["L0", "L1", "L2"])
        counts = {"L0": 0, "L1": 0, "L2": 0}
        for rec in records:
            lvl = str(rec.get("level"))
            if lvl in counts:
                counts[lvl] += 1
        metrics.set_memory_counts(counts)
    except Exception:
        logger.error("获取记忆条目数失败", exc_info=True)

    return metrics.snapshot(localized=True)
