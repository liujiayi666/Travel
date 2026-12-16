import { describe, expect, it } from "vitest";

import { EventType, type BaseEvent } from "@ag-ui/core";

import { mapAgUiEvent } from "./runEventMapper";
import type { AgUiEventContext } from "./chatRunState";

const conversationId = "conversation-1";
const context: AgUiEventContext = {
  conversationId,
  run: {
    id: "run-1",
    conversationId,
    content: "杭州玩两天",
    phase: "sending",
    error: null,
    streamingText: "",
    interrupts: [],
    toolActivities: [],
    activeStepLabel: null,
    serverRunId: "server-run-1",
    agentRunId: "agent-run-1",
    completedExchange: null,
  },
};

const map = (event: BaseEvent, eventContext = context) => mapAgUiEvent(event, eventContext);

describe("mapAgUiEvent", () => {
  it("captures a matching server run id", () => {
    expect(
      map({
        type: EventType.RUN_STARTED,
        threadId: conversationId,
        runId: "server-run-2",
      }),
    ).toEqual({
      kind: "captureServerRunId",
      serverRunId: "server-run-2",
    });
  });

  it("fails when a run starts in another conversation", () => {
    expect(
      map({
        type: EventType.RUN_STARTED,
        threadId: "conversation-2",
        runId: "server-run-2",
      }),
    ).toEqual({
      kind: "markFailed",
      error: "The stream returned an unexpected conversation.",
    });
  });

  it("maps streaming text", () => {
    expect(
      map({
        type: EventType.TEXT_MESSAGE_CONTENT,
        messageId: "assistant-message",
        delta: "先去西湖。",
      }),
    ).toEqual({
      kind: "appendStreamingText",
      delta: "先去西湖。",
    });
  });

  it("maps tool lifecycle activity and normalizes an error", () => {
    expect(
      map({
        type: EventType.TOOL_CALL_START,
        toolCallId: "call-1",
        toolCallName: "get_weather",
        parentMessageId: "assistant-message",
        metadata: { step: 1 },
      }),
    ).toEqual({
      kind: "upsertToolActivity",
      activity: {
        callId: "call-1",
        step: 1,
        toolName: "get_weather",
        status: "started",
        errorCode: null,
      },
    });

    expect(
      map({
        type: EventType.TOOL_CALL_RESULT,
        messageId: "tool-message",
        toolCallId: "call-1",
        role: "tool",
        content: "failed",
        metadata: {
          step: 1,
          toolName: "get_weather",
          status: "error",
          errorCode: "timeout",
          durationMs: 42,
        },
      }),
    ).toEqual({
      kind: "upsertToolActivity",
      activity: {
        callId: "call-1",
        step: 1,
        toolName: "get_weather",
        status: "failed",
        errorCode: "timeout",
        durationMs: 42,
        phase: "execution",
      },
    });
  });

  it("maps planner step labels and ignores unknown events", () => {
    expect(
      map({
        type: EventType.STEP_STARTED,
        stepName: "planner",
        metadata: { label: "Planning…" },
      }),
    ).toEqual({ kind: "setActiveStepLabel", label: "Planning…" });

    expect(
      map({
        type: EventType.STEP_FINISHED,
        stepName: "planner",
      }),
    ).toEqual({ kind: "setActiveStepLabel", label: null });

    expect(map({ type: EventType.STATE_DELTA, delta: [] })).toEqual({
      kind: "ignore",
    });
  });

  it("captures only snapshot messages produced by the conversation service", () => {
    expect(
      map({
        type: EventType.MESSAGES_SNAPSHOT,
        messages: [],
        metadata: { source: "provider" },
      }),
    ).toEqual({ kind: "ignore" });

    expect(
      map({
        type: EventType.MESSAGES_SNAPSHOT,
        metadata: { source: "conversation-service" },
        messages: [
          {
            id: "user-message",
            role: "user",
            content: "杭州玩两天",
            metadata: {
              conversationId,
              createdAt: "2026-11-09T00:00:00Z",
            },
          },
          {
            id: "assistant-message",
            role: "assistant",
            content: "先去西湖。",
            metadata: {
              conversationId,
              createdAt: "2026-11-09T00:00:01Z",
            },
          },
        ],
      }),
    ).toMatchObject({
      kind: "captureCompletedExchange",
      messages: [
        { id: "user-message", role: "user" },
        { id: "assistant-message", role: "assistant" },
      ],
    });
  });

  it("distinguishes interrupted, completed, and missing-run outcomes", () => {
    const interrupt = {
      id: "budget-interrupt-1",
      reason: "budget_conflict",
      message: "预算不足",
    };

    expect(
      map({
        type: EventType.RUN_FINISHED,
        threadId: conversationId,
        runId: "server-run-1",
        outcome: { type: "interrupt", interrupts: [interrupt] },
      }),
    ).toEqual({ kind: "markInterrupted", interrupts: [interrupt] });

    expect(
      map({
        type: EventType.RUN_FINISHED,
        threadId: conversationId,
        runId: "server-run-1",
      }),
    ).toEqual({ kind: "markSyncing" });

    expect(
      map(
        {
          type: EventType.RUN_FINISHED,
          threadId: conversationId,
          runId: "server-run-1",
        },
        {
          ...context,
          run: { ...context.run, serverRunId: null },
        },
      ),
    ).toEqual({
      kind: "markFailed",
      error: "The response completed before streaming started.",
    });
  });

  it("maps a run error", () => {
    expect(
      map({
        type: EventType.RUN_ERROR,
        code: "provider_error",
        message: "generation failed",
      }),
    ).toEqual({ kind: "markFailed", error: "generation failed" });
  });
});
