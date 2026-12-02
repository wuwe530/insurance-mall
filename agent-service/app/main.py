from contextlib import asynccontextmanager
import asyncio
import sys
import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.agents.orchestrator import init_insurance_orchestrator

from app.core.config import settings
from app.core.exceptions import ApplicationError
from app.core.logging import configure_logging,get_logger

from app.modules.chat_threads.exceptions import ChatThreadNotFoundError

#日志配置
configure_logging(settings.logging.level)
#获取日志记录器
logger = get_logger(__name__)
#初始化生命周期钩子
@asynccontextmanager
async def lifespan(app: FastAPI):
    # 项目初始化
    logger.info("项目正在初始化...")
    # 导入数据库完整函数完成项目初始化
    from app.infra.database import check_database, close_database
    from app.infra.checkpointer import init_checkpointer, close_checkpointer
    close_rag = None
    try:
        await check_database()
        checkpointer = await init_checkpointer()
        app.state.checkpointer = checkpointer

        # 导入 RAG 模块就会初始化
        from app.rag import close_rag

        # 3.初始化保险顾问Agent
        app.state.agent = init_insurance_orchestrator(checkpointer)
        yield
    finally:
        # 关闭
        # 4.关闭RAG资源
        if close_rag is not None:
            close_rag()
        await close_database()
        await close_checkpointer()
#初始化FastAPI
app = FastAPI(
    title = settings.app.name,
    debug = settings.app.debug,
    lifespan = lifespan
)
# 统一处理异常信息，发现是ChatThreadNotFoundError，返回对应的错误状态码和错误信息
@app.exception_handler(ChatThreadNotFoundError)
def handle_exception(request: Request, exc: Exception):
    logger.error(f"处理异常, 请求路径: {request.url}, 异常信息: {exc}")
    return JSONResponse(
        status_code=400,
        content={
            "code": "CHAT_THREAD_NOT_FOUND",
            "message": "会话不存在或者不属于当前用户"
        }
    )
@app.exception_handler(ApplicationError)
async def handle_application_error(
    request: Request,
    exc: ApplicationError, # 捕获到的异常（这里用自定义异常基类捕获，所有业务异常都会匹配到）
) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code, # 异常中自带status
        content={
            "code": exc.code,        # 异常中自带code
            "message": exc.message,  # 异常中自带message
        },
    )
from app.modules.chat.router import router as chat_router
from app.modules.product.router import router as product_router
from app.modules.chat_threads.router import router as chat_thread_router
app.include_router(chat_router)
app.include_router(chat_thread_router)
# 创建 app 后注册路由
app.include_router(product_router)


#测试接口，健康检查
@app.get("/healthy",summary="健康检查接口：")
async def healthy()->dict[str, str]:
    logger.info("健康检测接口正常调用：")
    return {"status": "ok"}

def selector_event_loop() -> asyncio.AbstractEventLoop:
    """Windows 下 psycopg 异步连接需要 SelectorEventLoop。"""

    return asyncio.SelectorEventLoop()


if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host=settings.app.host,
        port=settings.app.port,
        reload=False,
        # uvicorn 的 "asyncio" 在 Windows 且未启用子进程时会选 ProactorEventLoop，
        # 这里显式使用 SelectorEventLoop，避免 psycopg 报兼容性错误
        loop="app.main:selector_event_loop" if sys.platform == "win32" else "auto",
    )