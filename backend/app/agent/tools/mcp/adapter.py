from datetime import UTC, datetime

import jsonschema
from jsonschema.exceptions import SchemaError as JsonSchemaSchemaError
from jsonschema.exceptions import ValidationError as JsonSchemaValidationError
from jsonschema.validators import validator_for
from pydantic import ValidationError as PydanticValidationError

from app.agent.context import AgentRuntimeContext
from app.agent.contracts import ToolCall, ToolDefinition, ToolResult
from app.agent.tools.base import Tool
from app.agent.tools.errors import (
    McpInvalidResultError,
    McpInvalidToolDefinitionError,
    ToolExecutionError,
    ToolInvalidArgumentsError,
)
from app.agent.tools.mcp.client import McpClient, McpToolDescriptor


class McpToolAdapter(Tool):
    def __init__(
        self,
        *,
        server_id: str,
        public_name: str,
        descriptor: McpToolDescriptor,
        client: McpClient,
        parallel_safe: bool,
    ) -> None:

        self._server_id = server_id
        self._descriptor = descriptor
        self._client = client
        self.parallel_safe = parallel_safe

        description = (descriptor.description or "").strip()
        if not description:
            description = f"MCP tool {descriptor.remote_name}"

        try:
            self.definition = ToolDefinition(
                name=public_name,
                description=description,
                parameters=descriptor.input_schema,
            )
            validator_for(descriptor.input_schema).check_schema(descriptor.input_schema)
        except (PydanticValidationError, JsonSchemaSchemaError) as exc:
            raise McpInvalidToolDefinitionError(
                f"Invalid MCP tool definition: {descriptor.remote_name}"
            ) from exc

    def _validate_call(self, call: ToolCall) -> None:
        if call.name != self.definition.name:
            raise ToolExecutionError("MCP adapter received a different tool call")

        try:
            jsonschema.validate(
                instance=call.arguments,
                schema=self.definition.parameters,
            )
        except JsonSchemaValidationError as exc:
            raise ToolInvalidArgumentsError("MCP tool arguments are invalid") from exc

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        self._validate_call(call)

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        self._validate_call(call)

        outcome = await self._client.call_tool(
            self._descriptor.remote_name,
            call.arguments,
        )

        if outcome.is_error:
            return ToolResult(
                call_id=call.id,
                name=self.definition.name,
                status="error",
                error_code="mcp_tool_error",
            )

        if not isinstance(outcome.structured_content, dict):
            raise McpInvalidResultError("MCP tool did not return structured object content")

        return ToolResult(
            call_id=call.id,
            name=self.definition.name,
            status="success",
            data=outcome.structured_content,
            source=f"mcp:{self._server_id}",
            observed_at=datetime.now(UTC),
        )
