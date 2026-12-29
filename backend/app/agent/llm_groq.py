from app.agent.llm import LLMResponse, ToolCall

from typing import Any
from groq import Groq

import time

class GroqClient:
    def __init__(self, api_key:str, model: str = "openai/gpt-oss-120b") -> None:
        self._client = Groq(api_key=api_key)
        self._model = model
    
    def complete(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]]) -> LLMResponse:
        started = time.perf_counter()

        completion = self._client.chat.completions.create(
            model=self._model,
            messages=messages,
            tools=tools
        )

        latency_ms = (time.perf_counter() - started) * 1000

        message = completion.choices[0].message
        usage = completion.usage

        tool_calls = [
            ToolCall(
                id=tool_call.id,
                name=tool_call.function.name,
                arguments=tool_call.function.arguments,
            )
            for tool_call in (message.tool_calls or [])
        ]


        return LLMResponse(
            input_tokens=usage.prompt_tokens if usage else 0,
            output_tokens=usage.completion_tokens if usage else 0,
            content=message.content,
            tool_calls=tool_calls,
            model=getattr(completion, "model", None) or self._model,
            latency_ms=latency_ms,
        )
