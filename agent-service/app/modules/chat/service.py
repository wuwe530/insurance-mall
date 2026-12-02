from collections.abc import AsyncIterator
from fastapi.sse import ServerSentEvent
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph.state import CompiledStateGraph
from langgraph.stream import CustomTransformer
from langgraph.types import Command
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.schemas import AdditionalInfo
from app.modules.chat.schemas import ChatRequest
from app.modules.chat_threads.exceptions import ChatThreadNotFoundError
from app.modules.chat_threads.repository import ChatThreadRepository
from app.core.logging import get_logger
logger = get_logger(__name__)


class ChatService:
    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def validate_thread(self, thread_id, user_id: int) -> None:
        """校验会话是否属于当前用户"""
        thread = await self.repository.find_owned(thread_id, user_id)
        if thread is None:
            raise ChatThreadNotFoundError

    async def stream_chat(
        self,
        user_id: int,
        request: ChatRequest,
    ) -> AsyncIterator[ServerSentEvent]:
        # 1.校验会话是否属于当前用户
        await self.validate_thread(request.thread_id, user_id)

        # 2.校验通过后，调用Agent

        # 2.1.准备Agent输入
        if request.decision is not None:
            _input = Command(resume=request.decision)
        else:
            _input = {"messages": [HumanMessage(content=request.message)]}

        config = {"configurable": {"thread_id": str(request.thread_id)}}

        # 2.2.使用v3协议获取异步事件流
        stream = await self.agent.astream_events(
            _input,
            config,
            version="v3",
            transformers=[CustomTransformer],
            context={"user_id": user_id},
        )

        # 2.2.1.记录AIMessage的ID和引用信息
        final_message_id: str | None = None
        current_message_id: str | None = None
        streamed_text = False
        additional_info: dict[str, AdditionalInfo] = {}

        async for event in stream:
            method = event.get("method")

            if method == "messages":
                # v3 的 messages 事件 data 是 (payload, metadata) 元组
                raw_data = event.get("params", {}).get("data")
                payload = raw_data[0] if isinstance(raw_data, tuple) else raw_data

                # 2.2.2.完整消息：非流式模型或节点直接返回的消息
                if isinstance(payload, AIMessage):
                    text = payload.text
                    # 如果这条消息已经通过增量事件输出过，跳过，避免重复
                    if current_message_id and payload.id == current_message_id and streamed_text:
                        continue
                    if payload.id:
                        final_message_id = payload.id
                        current_message_id = payload.id
                    if text:
                        yield ServerSentEvent(raw_data=text, event="message")
                    continue

                if not isinstance(payload, dict):
                    continue

                event_type = payload.get("event")

                # 2.2.3.消息开始：记录最终消息ID
                if event_type == "message-start":
                    message_id = payload.get("id") or payload.get("message_id")
                    if message_id:
                        final_message_id = str(message_id)
                        current_message_id = str(message_id)
                    streamed_text = False
                    continue

                # 2.2.4.文本增量
                delta = payload.get("delta")
                if isinstance(delta, dict) and delta.get("text"):
                    streamed_text = True
                    yield ServerSentEvent(raw_data=delta["text"], event="message")

            if method == "custom":
                data = event.get("params", {}).get("data")
                if isinstance(data, dict) and data.get("type") == "additional_info":
                    sources = data.get("data", {})
                    if isinstance(sources, dict):
                        additional_info.update(sources)
                    yield ServerSentEvent(data=sources, event="additional_info")

        interrupts = await stream.interrupts()
        for item in interrupts:
            yield ServerSentEvent(data=item.value, event="interrupt")

        # 中断状态下更新 state 会清空 interrupt，导致后续 resume 失效，因此只在正常结束时保存引用信息
        if not interrupts and final_message_id and additional_info:
            try:
                await self.agent.aupdate_state(
                    config,
                    {"additional_info": {final_message_id: additional_info}},
                )
            except Exception:
                # 引用信息保存失败不影响本次对话的完成事件
                logger.exception("保存引用信息失败", thread_id=str(request.thread_id))

        # 2.6.返回结束标识
        yield ServerSentEvent(raw_data="[DONE]", event="done")
