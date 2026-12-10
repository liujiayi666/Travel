# LangChain Adapter Rules

These rules apply to `backend/app/llm_langchain/` and supplement the root and backend `AGENTS.md` files.

## Framework first

- Do not reimplement capabilities LangChain already provides. Inspect the installed LangChain API and use its native abstractions before writing adapter code.
- For structured output, use `BaseChatModel.with_structured_output(..., include_raw=True)`. Do not manually recreate schema binding, tool-call extraction, and parsing with `bind_tools()` plus a custom parser.
- Pass an existing Pydantic model or JSON Schema directly to `with_structured_output()`. Do not add a parallel schema-spec DTO unless schemas are genuinely selected dynamically at runtime and LangChain's native inputs cannot represent the need.
- When Planner starts binding executable tools, define LangChain `BaseTool` / `StructuredTool` instances, bind them directly, and invoke each `AIMessage.tool_calls` entry with `tool.ainvoke(tool_call)`. Reuse the server-owned Tool/MCP registry instead of moving authorization into prompts.
- For non-streaming calls, use `ainvoke()`. For streaming calls, use `astream()` and LangChain message aggregation utilities rather than parsing provider events manually.
- Use LangChain message classes and conversion utilities rather than maintaining a parallel message model.
- Before adding retries, callbacks, token metadata extraction, or provider construction helpers, check whether LangChain or its provider package already exposes the behavior.

## Application-owned glue

Only hand-write code that connects LangChain to Travel Copilot's permanent boundaries:

- consume LangChain-native `AIMessage`, `usage_metadata`, `tool_calls`, and `with_structured_output()` parsed values directly; do not create parallel `ChatRequest`, `ChatResult`, `ChatUsage`, or structured-output DTO layers;
- keep only genuine security and observability glue, such as duplicate tool-name checks, allowlisting, trace metadata, and fail-closed ToolCall validation; LangChain owns tool argument validation and `ToolMessage` construction;
- fail closed when usage metadata, response state, ToolCall IDs, or structured output are missing or invalid;
- preserve original `AIMessage` continuation data when later turns need to replay it;
- translate failures into the application error taxonomy;
- enforce application token limits and never silently rewrite requested budgets;
- close application-owned HTTP clients and propagate cancellation.

## When the framework lacks a capability

Do not silently build a replacement. First document the exact LangChain version and missing behavior, then add the smallest local adapter with focused tests. If the missing behavior is generic LLM infrastructure, prefer upgrading or configuring LangChain over maintaining a permanent custom implementation.
