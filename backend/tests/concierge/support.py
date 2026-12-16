from types import SimpleNamespace
from typing import Any

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage


class FakeConciergeGraph:
    def __init__(
        self,
        *,
        error: BaseException | None = None,
        state_error: Exception | None = None,
        chunks: tuple[str, ...] = ("推荐九州，", "适合自然风光。"),
        message_nodes: tuple[str, ...] = (),
        updates: tuple[dict[str, dict[str, Any]], ...] = (),
    ) -> None:
        self.error = error
        self.state_error = state_error
        self.chunks = chunks
        self.message_nodes = message_nodes
        self.updates = updates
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
        assert stream_mode == ["messages", "updates"]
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
