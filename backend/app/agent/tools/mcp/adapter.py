import json
from datetime import UTC, datetime
from typing import Literal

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
from app.agent.tools.mcp.client import (
    McpCallResult,
    McpClient,
    McpToolDescriptor,
)

MAX_TEXT_JSON_RESULT_CHARS = 200_000


class McpToolAdapter(Tool):
    def __init__(
        self,
        *,
        server_id: str,
        public_name: str,
        descriptor: McpToolDescriptor,
        client: McpClient,
        parallel_safe: bool,
        result_mode: Literal["structured", "text_json"] = "structured",
    ) -> None:

        self._server_id = server_id
        self._descriptor = descriptor
        self._client = client
        self.parallel_safe = parallel_safe
        self._result_mode = result_mode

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

    def _normalize_result(self, outcome: McpCallResult) -> dict:
        if isinstance(outcome.structured_content, dict):
            return outcome.structured_content

        if self._result_mode != "text_json":
            raise McpInvalidResultError("MCP tool did not return structured object content")

        if not outcome.text_content:
            raise McpInvalidResultError("MCP tool did not return JSON text content")

        text = "\n".join(outcome.text_content)
        if len(text) > MAX_TEXT_JSON_RESULT_CHARS:
            raise McpInvalidResultError("MCP tool JSON text result exceeded size limit")

        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            raise McpInvalidResultError("MCP tool returned invalid JSON text content") from exc

        if not isinstance(parsed, dict):
            raise McpInvalidResultError("MCP tool JSON text content must be an object")
        return parsed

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

        data = self._normalize_result(outcome)

        return ToolResult(
            call_id=call.id,
            name=self.definition.name,
            status="success",
            data=data,
            source=f"mcp:{self._server_id}",
            observed_at=datetime.now(UTC),
        )
