from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field, model_validator


class ChatRequest(BaseModel):
    """基础对话请求"""

    thread_id: UUID
    message: str | None = Field(default=None, min_length=1)
    decision: dict[str, Any] | None = None

    @model_validator(mode="after")
    def check_payload(self):
        if not self.message and self.decision is None:
            raise ValueError("message 和 decision 至少需要提供一个")
        return self
