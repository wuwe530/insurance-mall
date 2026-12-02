from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession
from langgraph.graph.state import CompiledStateGraph
from langchain_core.messages import AIMessage, HumanMessage

from .repository import ChatThreadRepository
from .models import ChatThread
from .schemas import (
    ChatHistoryResponse,
    ChatMessageResponse,
)
from .exceptions import ChatThreadNotFoundError


class ChatThreadService:
    def __init__(
        self,
        session: AsyncSession,
        agent: CompiledStateGraph,
    ):
        self.session = session
        self.repository = ChatThreadRepository(session)
        self.agent = agent

    async def add(self, user_id: int, title: str):
        async with self.session.begin():
            chat_thread = ChatThread(user_id=user_id, title=title)
            await self.repository.add(chat_thread)
            # 刷新出数据库生成的 created_at / updated_at，避免响应校验失败
            await self.session.flush()
            await self.session.refresh(chat_thread)
        return chat_thread

    async def list_by_user(self, user_id: int) -> list[ChatThread]:
        return await self.repository.list_by_user(user_id)

    async def delete(
            self,
            thread_id: UUID,
            user_id: int,
    ) -> None:
        async with self.session.begin():
            # 1.校验会话归属
            thread = await self.repository.find_owned(thread_id, user_id)
            if thread is None:
                raise ChatThreadNotFoundError

            # 2.删除Checkpointer中的会话状态
            checkpointer = getattr(self.agent, "checkpointer", None)
            if checkpointer is not None:
                await checkpointer.adelete_thread(str(thread_id))

            # 3.删除会话元数据
            await self.repository.delete(thread)

    async def rename(
        self,
        thread_id: UUID,
        user_id: int,
        title: str,
    ) -> ChatThread:
        async with self.session.begin():
            thread = await self.repository.find_owned(thread_id, user_id)
            if thread is None:
                raise ChatThreadNotFoundError

            thread.title = title
            await self.session.flush()
            await self.session.refresh(thread)

        return thread

    async def get_history(
        self,
        thread_id: UUID,
        user_id: int,
    ) -> ChatHistoryResponse:
        # 1.校验会话归属
        thread = await self.repository.find_owned(thread_id, user_id)
        if thread is None:
            raise ChatThreadNotFoundError

        # 2.读取Agent最新状态
        config = {"configurable": {"thread_id": str(thread_id)}}
        snapshot = await self.agent.aget_state(config)

        # 3.读取additional_info
        additional_infos = snapshot.values.get("additional_info") or {}

        # 4.处理消息历史
        messages = []
        for message in snapshot.values.get("messages", []):
            # 4.1.只保留用户消息和AI消息
            if isinstance(message, HumanMessage):
                role = "user"
            elif isinstance(message, AIMessage):
                role = "assistant"
            else:
                continue

            # 4.2.组装信息
            if message.text:
                additional_info = additional_infos.get(message.id)
                if additional_info is None and message.id is not None:
                    additional_info = additional_infos.get(str(message.id))
                messages.append(
                    ChatMessageResponse(
                        role=role,
                        content=message.text,
                        additional_info=additional_info,
                    )
                )

        # 5.处理interrupt
        interrupts = None
        if hasattr(snapshot, 'interrupts') and snapshot.interrupts:
            interrupts = snapshot.interrupts
        elif hasattr(snapshot, 'tasks') and snapshot.tasks:
            for task in snapshot.tasks:
                if hasattr(task, 'interrupts') and task.interrupts:
                    interrupts = task.interrupts
                    break


        return ChatHistoryResponse(
            thread_id=thread_id,
            messages=messages,
            interrupt = interrupts[0].value if interrupts else None
        )