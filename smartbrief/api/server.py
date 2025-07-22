# smartbrief/api/server.py

from fastapi import FastAPI

# 创建 FastAPI 应用实例
app = FastAPI(
    title="Uncocoon API",
    description="用于与 Uncocoon 系统交互的 API，提供报告生成、状态查询等功能。",
    version="0.1.0",
)


@app.get("/health", tags=["General"])
async def health_check():
    """
    健康检查端点，用于验证服务是否正常运行。
    """
    return {"status": "ok"}


# 在这里，我们将逐步添加更多的 API 端点
# 例如: /api/v1/report, /api/v1/status 等
