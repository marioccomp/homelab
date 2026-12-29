from pydantic import BaseModel, Field
from typing import Any, Protocol

class ToolCall(BaseModel):
    id: str
    name: str
    arguments: str

class LLMResponse(BaseModel):
    input_tokens: int
    output_tokens: int
    content: str | None = None
    tool_calls: list[ToolCall] = Field(default_factory=list)
    model: str
    latency_ms: float   

class LLMClient(Protocol):
    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMResponse:
        ...