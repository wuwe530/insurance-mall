from typing import Annotated, Any, Literal, NotRequired

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field


Intent = Literal[
    "recommendation_plan",
    "claim",
    "human_handoff",
    "chitchat",
    "fallback",
]


class RouteResult(BaseModel):
    """意图识别结果"""

    intent: Intent = Field(description="用户本轮消息对应的工作流")
    reason: str = Field(default="", description="判断理由")


class InsuranceAgentContext(BaseModel):
    """Agent 运行时上下文"""

    user_id: int


AdditionalInfo = dict[str, Any]


def merge_additional_info(
    left: dict[str, AdditionalInfo] | None,
    right: dict[str, AdditionalInfo] | None,
) -> dict[str, AdditionalInfo]:
    """按照 AI 消息 id 合并引用信息"""

    if not left:
        return dict(right or {})
    if not right:
        return left

    merged = dict(left)
    merged.update(right)
    return merged


class InsuranceAgentState(MessagesState):
    """保险顾问主 Graph 状态"""

    active_workflow: NotRequired[Intent]  # 本轮对话激活的工作流
    previous_workflow: NotRequired[Intent]  # 上一轮对话激活的工作流
    additional_info: Annotated[  # 记录 AI 回答中的引用来源信息
        dict[str, AdditionalInfo],
        merge_additional_info,
    ]
