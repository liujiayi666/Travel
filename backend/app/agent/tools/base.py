from typing import Protocol

from app.agent.context import AgentRuntimeContext
from app.agent.contracts import ToolCall, ToolDefinition, ToolResult


class Tool(Protocol):
    definition: ToolDefinition
    parallel_safe: bool

    async def execute(self, call: ToolCall, context: AgentRuntimeContext) -> ToolResult: ...
    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None: ...
