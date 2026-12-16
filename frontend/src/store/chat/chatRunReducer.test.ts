import { beforeEach, describe, expect, it } from "vitest";

import { EventType, type Interrupt as AGUIInterrupt } from "@ag-ui/core";

import {
  appendStreamingText,
  beginResume,
  beginSyncRetry,
  bindConversation,
  cancelRun,
  claimForSending,
  clearAll,
  clearConversation,
  enqueueRun,
  markFailed,
  markSyncFailed,
  removeRun,
  retryFailed,
} from "./chatRunCommands";
import { reduceChatRuns } from "./chatRunReducer";
import { useChatRuntimeStore } from "./chatRuntimeStore";

const conversationId = "conversation-1";

const enqueueExisting = (runId = "run-1", content = "杭州玩两天") =>
  reduceChatRuns(
    useChatRuntimeStore.getState().runsById,
    enqueueRun({ runId, conversationId, content }),
  );

const enqueueSending = (runId = "run-1", content = "杭州玩两天") => {
  const enqueued = reduceChatRuns(
    useChatRuntimeStore.getState().runsById,
    enqueueRun({ runId, conversationId, content }),
  );
  return reduceChatRuns(enqueued.runsById, claimForSending(runId));
};

describe("chatRunReducer", () => {
  beforeEach(() => {
    useChatRuntimeStore.setState({ runsById: {} });
  });

  it("moves a new chat from creation to awaiting send", () => {
    let state = useChatRuntimeStore.getState().runsById;
    let result = reduceChatRuns(
      state,
      enqueueRun({ runId: "run-1", conversationId: null, content: "杭州玩两天" }),
    );
    state = result.runsById;
    expect(result.result).toEqual({
      status: "accepted",
      runId: "run-1",
      run: expect.objectContaining({ phase: "creating-conversation" }),
    });

    result = reduceChatRuns(state, bindConversation({ runId: "run-1", conversationId }));
    expect(result.runsById["run-1"]).toMatchObject({
      conversationId,
      phase: "awaiting-send",
    });
  });

  it("lets only one caller claim the same run", () => {
    const initial = enqueueExisting();
    const first = reduceChatRuns(initial.runsById, claimForSending("run-1"));
    const second = reduceChatRuns(first.runsById, claimForSending("run-1"));

    expect(first.result.status).toBe("accepted");
    expect(second.result).toMatchObject({
      status: "rejected",
      reason: "invalid-transition",
    });
    expect(second.runsById["run-1"].phase).toBe("sending");
  });

  it("tracks streaming text and tool lifecycle by call id", () => {
    const streaming = enqueueSending();
    let current = reduceChatRuns(
      streaming.runsById,
      appendStreamingText({ runId: "run-1", delta: "先去西湖。" }),
    );
    current = reduceChatRuns(current.runsById, {
      type: "applyAgUiEvent",
      runId: "run-1",
      conversationId,
      event: {
        type: EventType.TOOL_CALL_START,
        toolCallId: "call-weather",
        toolCallName: "get_weather",
        parentMessageId: "assistant-message",
      },
    });
    current = reduceChatRuns(current.runsById, {
      type: "applyAgUiEvent",
      runId: "run-1",
      conversationId,
      event: {
        type: EventType.TOOL_CALL_RESULT,
        toolCallId: "call-weather",
        parentMessageId: "assistant-message",
        content: "ok",
        metadata: {
          step: 1,
          toolName: "get_weather",
          status: "success",
          durationMs: 42,
        },
      },
    });

    expect(current.runsById["run-1"]).toMatchObject({
      phase: "sending",
      streamingText: "先去西湖。",
      toolActivities: [
        {
          callId: "call-weather",
          status: "success",
          durationMs: 42,
        },
      ],
    });
  });

  it("keeps partial text when a stream fails", () => {
    const streaming = enqueueSending();
    const withText = reduceChatRuns(
      streaming.runsById,
      appendStreamingText({ runId: "run-1", delta: "先去西湖。" }),
    );
    const failed = reduceChatRuns(
      withText.runsById,
      markFailed({ runId: "run-1", error: "generation failed" }),
    );

    expect(failed.runsById["run-1"]).toMatchObject({
      phase: "failed",
      streamingText: "先去西湖。",
      error: "generation failed",
    });
  });

  it("retries a failed send without creating a new run", () => {
    const sending = enqueueSending();
    const failed = reduceChatRuns(
      sending.runsById,
      markFailed({ runId: "run-1", error: "temporary failure" }),
    );
    const retried = reduceChatRuns(failed.runsById, retryFailed("run-1"));

    expect(retried.runsById["run-1"]).toMatchObject({
      id: "run-1",
      conversationId,
      phase: "awaiting-send",
      error: null,
    });
  });

  it("cancels an active send while preserving partial text", () => {
    const streaming = enqueueSending();
    const streamingResult = reduceChatRuns(
      streaming.runsById,
      appendStreamingText({ runId: "run-1", delta: "先去" }),
    );
    const cancelled = reduceChatRuns(streamingResult.runsById, cancelRun("run-1"));

    expect(cancelled.runsById["run-1"]).toMatchObject({
      phase: "cancelled",
      streamingText: "先去",
      error: null,
    });
  });

  it("rejects cancellation after the run has failed", () => {
    const failed = reduceChatRuns(
      enqueueSending().runsById,
      markFailed({ runId: "run-1", error: "generation failed" }),
    );
    const cancelled = reduceChatRuns(failed.runsById, cancelRun("run-1"));

    expect(cancelled.result).toMatchObject({
      status: "rejected",
      reason: "invalid-transition",
    });
  });

  it("rejects a late failure after the run was cancelled", () => {
    const sending = enqueueSending();
    const cancelled = reduceChatRuns(sending.runsById, cancelRun("run-1"));
    const failed = reduceChatRuns(
      cancelled.runsById,
      markFailed({ runId: "run-1", error: "late stream error" }),
    );

    expect(failed.result).toMatchObject({
      status: "rejected",
      reason: "invalid-transition",
    });
    expect(failed.runsById["run-1"].phase).toBe("cancelled");
  });

  it("cleans a cancelled new-chat run when another draft is enqueued", () => {
    const first = reduceChatRuns(
      {},
      enqueueRun({ runId: "run-1", conversationId: null, content: "杭州玩两天" }),
    );
    const cancelled = reduceChatRuns(first.runsById, cancelRun("run-1"));
    const next = reduceChatRuns(
      cancelled.runsById,
      enqueueRun({ runId: "run-2", conversationId: null, content: "去苏州" }),
    );

    expect(Object.keys(next.runsById)).toEqual(["run-2"]);
    expect(next.runsById["run-2"]).toMatchObject({
      conversationId: null,
      phase: "creating-conversation",
      content: "去苏州",
    });
  });

  it("replaces a cancelled run when the conversation continues", () => {
    const sending = enqueueSending();
    const cancelled = reduceChatRuns(sending.runsById, cancelRun("run-1"));
    const next = reduceChatRuns(
      cancelled.runsById,
      enqueueRun({
        runId: "run-2",
        conversationId,
        content: "换一个方案",
      }),
    );

    expect(Object.keys(next.runsById)).toEqual(["run-2"]);
    expect(next.runsById["run-2"]).toMatchObject({
      conversationId,
      content: "换一个方案",
      phase: "awaiting-send",
    });
  });

  it("does not bind a run that was removed during creation", () => {
    const enqueued = reduceChatRuns(
      {},
      enqueueRun({ runId: "run-1", conversationId: null, content: "杭州玩两天" }),
    );
    const removed = reduceChatRuns(enqueued.runsById, removeRun("run-1"));
    const bound = reduceChatRuns(
      removed.runsById,
      bindConversation({ runId: "run-1", conversationId }),
    );

    expect(removed.runsById).toEqual({});
    expect(bound.result).toMatchObject({
      status: "rejected",
      reason: "run-not-found",
    });
  });

  it("clears pending work for only the unavailable conversation", () => {
    const first = reduceChatRuns(
      {},
      enqueueRun({ runId: "run-a", conversationId: "conversation-a", content: "A" }),
    );
    const second = reduceChatRuns(
      first.runsById,
      enqueueRun({ runId: "run-b", conversationId: "conversation-b", content: "B" }),
    );
    const cleared = reduceChatRuns(second.runsById, clearConversation("conversation-a"));

    expect(Object.values(cleared.runsById)).toEqual([
      expect.objectContaining({ conversationId: "conversation-b" }),
    ]);
  });

  it("moves an interrupted run back to sending only once", () => {
    const sending = reduceChatRuns(enqueueSending().runsById, {
      type: "applyAgUiEvent",
      runId: "run-1",
      conversationId,
      event: {
        type: EventType.RUN_STARTED,
        threadId: conversationId,
        runId: "server-run-1",
      },
    });
    const interrupt: AGUIInterrupt = {
      id: "budget-interrupt-1",
      reason: "budget_conflict",
      message: "当前方案超出预算。",
      metadata: {},
    };
    const interrupted = reduceChatRuns(sending.runsById, {
      type: "applyAgUiEvent",
      runId: "run-1",
      conversationId,
      event: {
        type: EventType.RUN_FINISHED,
        threadId: conversationId,
        runId: "server-run-1",
        outcome: {
          type: "interrupt",
          interrupts: [interrupt],
        },
      },
    });
    const resumed = reduceChatRuns(interrupted.runsById, beginResume("run-1"));
    const resumedAgain = reduceChatRuns(resumed.runsById, beginResume("run-1"));

    expect(interrupted.runsById["run-1"]).toMatchObject({
      phase: "awaiting-input",
      interrupts: [interrupt],
    });
    expect(resumed.result.status).toBe("accepted");
    expect(resumedAgain.result.status).toBe("rejected");
  });

  it("moves sync failure into retry and rejects another retry", () => {
    const sending = enqueueSending();
    const syncing = reduceChatRuns(sending.runsById, {
      type: "markSyncing",
      runId: "run-1",
    });
    const failed = reduceChatRuns(
      syncing.runsById,
      markSyncFailed({ runId: "run-1", error: "history unavailable" }),
    );
    const retried = reduceChatRuns(failed.runsById, beginSyncRetry("run-1"));
    const retriedAgain = reduceChatRuns(retried.runsById, beginSyncRetry("run-1"));

    expect(failed.runsById["run-1"].phase).toBe("sync-failed");
    expect(retried.runsById["run-1"].phase).toBe("syncing-history");
    expect(retriedAgain.result.status).toBe("rejected");
  });

  it("clears all runs through the command API", () => {
    const enqueued = enqueueExisting();
    const cleared = reduceChatRuns(enqueued.runsById, clearAll());

    expect(cleared.runsById).toEqual({});
    expect(useChatRuntimeStore.getState().dispatch(clearAll())).toMatchObject({
      status: "accepted",
      runId: null,
      run: null,
    });
    expect(useChatRuntimeStore.getState().runsById).toEqual({});
  });
});
