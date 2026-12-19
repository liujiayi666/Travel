from dataclasses import replace
from types import SimpleNamespace
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langgraph.runtime import Runtime

from app.agents.concierge.graph import build_concierge_graph
from app.agents.concierge.nodes import respond
from app.agents.concierge.state import ConciergeState


def build_test_concierge_graph(
    *,
    chat_model=None,
    tools=(),
    checkpointer=None,
    store=None,
):
    del chat_model, tools
    return build_concierge_graph(
        checkpointer=checkpointer,
        store=store,
    )


async def invoke_respond_agent(
    state: ConciergeState,
    runtime: Any,
    *,
    tools=(),
) -> dict[str, Any]:
    context = replace(runtime.context, tools=tuple(tools))
    return await respond(
        state,
        Runtime(context=context, store=runtime.store),
    )


class FakeConciergeGraph:
    def __init__(
        self,
        *,
        error: BaseException | None = None,
        state_error: Exception | None = None,
        chunks: tuple[str, ...] = ("推荐九州，", "适合自然风光。"),
        message_nodes: tuple[str, ...] = (),
        updates: tuple[dict[str, dict[str, Any]], ...] = (),
        values: dict[str, Any] | None = None,
    ) -> None:
        self.error = error
        self.state_error = state_error
        self.chunks = chunks
        self.message_nodes = message_nodes
        self.updates = updates
        self.values = values
        self.inputs: list[dict[str, Any]] = []
        self.configs: list[dict[str, Any]] = []
        self.contexts: list[Any] = []

    async def astream(
        self,
        input: dict[str, Any],
        *,
        config: dict[str, Any],
        context: Any,
        stream_mode: list[str],
    ):
        assert stream_mode == ["messages", "updates", "custom"]
        self.inputs.append(input)
        self.configs.append(config)
        self.contexts.append(context)

        if self.error is not None:
            raise self.error

        for update in self.updates:
            yield "updates", update

        for index, delta in enumerate(self.chunks):
            yield (
                "messages",
                (
                    AIMessageChunk(
                        id="assistant-1",
                        content=delta,
                    ),
                    {
                        "langgraph_node": (
                            self.message_nodes[index]
                            if index < len(self.message_nodes)
                            else "respond"
                        ),
                    },
                ),
            )

    async def aget_state(self, config: dict[str, Any]):
        del config
        if self.state_error is not None:
            raise self.state_error
        if self.values is not None:
            return SimpleNamespace(values=self.values)
        return SimpleNamespace(
            values={
                "messages": [
                    HumanMessage(id="user-1", content="推荐一个日本目的地。"),
                    AIMessage(id="assistant-1", content="推荐九州，适合自然风光。"),
                ]
            }
        )

    async def aupdate_state(
        self,
        config: dict[str, Any],
        values: dict[str, Any],
    ) -> None:
        del config, values
