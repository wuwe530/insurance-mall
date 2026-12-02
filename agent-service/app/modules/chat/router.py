from dataclasses import dataclass
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Request
from fastapi.sse import EventSourceResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from .schemas import ChatRequest
from .service import ChatService

router = APIRouter(prefix="/api/v1/chat", tags=["与AI对话接口"])


@dataclass
class ChatContext:
    service: ChatService
    request: ChatRequest
    user_id: int


async def get_chat_context(
    payload: ChatRequest,
    request: Request,
    user_id: Annotated[int, Header(alias="x-user-id")],
    session: AsyncSession = Depends(get_session),
) -> ChatContext:
    # 1.创建ChatService
    agent = request.app.state.agent
    service = ChatService(session, agent)

    # 2.在依赖阶段校验会话，异常可以被全局异常处理器捕获并返回 JSON
    await service.validate_thread(payload.thread_id, user_id)

    return ChatContext(service=service, request=payload, user_id=user_id)


@router.post("", response_class=EventSourceResponse)
async def chat(
    ctx: ChatContext = Depends(get_chat_context),
):
    # Generator, 用yield不断生成内容，形成动态列表
    async for sse in ctx.service.stream_chat(ctx.user_id, ctx.request):
        yield sse
