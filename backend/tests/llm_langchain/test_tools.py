import pytest
from langchain_core.messages import AIMessage, ToolMessage
from langchain_core.tools import StructuredTool
from pydantic import BaseModel

from app.llm_langchain.results import require_tool_calls
from app.llm_langchain.tools import index_tools


class EchoInput(BaseModel):
    city: str


async def echo_city(city: str) -> dict[str, str]:
    return {"city": city}


@pytest.mark.anyio
async def test_langchain_tool_executes_native_tool_call_and_returns_tool_message() -> None:
    tool = StructuredTool.from_function(
        coroutine=echo_city,
        name="echo_city",
        description="Echo a city.",
        args_schema=EchoInput,
    )
    tools = index_tools([tool])
    message = AIMessage(
        content="",
        usage_metadata={
            "input_tokens": 3,
            "output_tokens": 5,
            "total_tokens": 8,
        },
        tool_calls=[
            {
                "name": "echo_city",
                "args": {"city": "北京"},
                "id": "call_echo_1",
                "type": "tool_call",
            }
        ],
    )

    (call,) = require_tool_calls(message)
    result = await tools[call["name"]].ainvoke(call)

    assert isinstance(result, ToolMessage)
    assert result.tool_call_id == "call_echo_1"
    assert result.name == "echo_city"
    assert result.content == '{"city": "北京"}'


def test_index_tools_rejects_duplicate_names() -> None:
    first = StructuredTool.from_function(
        coroutine=echo_city,
        name="echo_city",
        description="Echo a city.",
        args_schema=EchoInput,
    )
    second = StructuredTool.from_function(
        coroutine=echo_city,
        name="echo_city",
        description="Echo another city.",
        args_schema=EchoInput,
    )

    with pytest.raises(ValueError, match="duplicate tool"):
        index_tools([first, second])
