import { beforeEach, describe, expect, it } from "vitest";

import { useChatRuntimeStore } from "./chatRuntimeStore";

describe("chatRuntimeStore", () => {
  beforeEach(() => {
    useChatRuntimeStore.getState().clearAll();
  });

  it("moves a new chat from creation to awaiting send", () => {
    const store = useChatRuntimeStore.getState();
    const runId = store.enqueueNewChat("杭州玩两天");

    expect(runId).toMatch(
      /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/,
    );
    expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
      conversationId: null,
      phase: "creating-conversation",
    });

    useChatRuntimeStore
      .getState()
      .bindConversation(runId, "conversation-1");

    expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
      conversationId: "conversation-1",
      phase: "awaiting-send",
    });
  });

  it("lets only one caller claim the same run", () => {
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage("conversation-1", "继续");
    const store = useChatRuntimeStore.getState();

    expect(store.claimForSending(runId)).toBe(true);
    expect(store.claimForSending(runId)).toBe(false);
    expect(useChatRuntimeStore.getState().runsById[runId].phase).toBe(
      "sending",
    );
  });

  it("tracks and clears the active AG-UI step label", () => {
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage("conversation-1", "北京到云南");
    const store = useChatRuntimeStore.getState();

    store.claimForSending(runId);
    store.setActiveStepLabel(runId, "Planning your itinerary…");
    expect(
      useChatRuntimeStore.getState().runsById[runId].activeStepLabel,
    ).toBe("Planning your itinerary…");

    store.setActiveStepLabel(runId, null);
    expect(
      useChatRuntimeStore.getState().runsById[runId].activeStepLabel,
    ).toBeNull();
  });

  it("retries a failed send without creating a new run", () => {
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage("conversation-1", "继续");
    const store = useChatRuntimeStore.getState();

    store.claimForSending(runId);
    store.markFailed(runId, "temporary failure");
    store.retryFailed(runId);

    expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
      id: runId,
      conversationId: "conversation-1",
      phase: "awaiting-send",
      error: null,
    });
  });

  it("cancels an active send while preserving its partial text", () => {
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage("conversation-1", "继续");
    const store = useChatRuntimeStore.getState();

    store.claimForSending(runId);
    store.appendStreamingText(runId, "先去");
    store.markCancelled(runId);

    expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
      phase: "cancelled",
      streamingText: "先去",
      error: null,
    });
  });

  it("merges tool lifecycle events by call id", () => {
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage("conversation-1", "杭州天气");
    const store = useChatRuntimeStore.getState();

    store.claimForSending(runId);
    store.upsertToolActivity(runId, {
      callId: "call-weather",
      step: 1,
      toolName: "get_weather",
      status: "started",
    });
    store.upsertToolActivity(runId, {
      callId: "call-weather",
      step: 1,
      toolName: "get_weather",
      status: "success",
      errorCode: null,
      durationMs: 42,
    });

    expect(
      useChatRuntimeStore.getState().runsById[runId].toolActivities,
    ).toEqual([
      {
        callId: "call-weather",
        step: 1,
        toolName: "get_weather",
        status: "success",
        errorCode: null,
        durationMs: 42,
      },
    ]);
  });

  it("replaces a cancelled run when the conversation continues", () => {
    const store = useChatRuntimeStore.getState();
    const cancelledRunId = store.enqueueConversationMessage(
      "conversation-1",
      "继续",
    );

    store.claimForSending(cancelledRunId);
    store.markCancelled(cancelledRunId);
    const nextRunId = store.enqueueConversationMessage(
      "conversation-1",
      "换一个方案",
    );

    expect(useChatRuntimeStore.getState().runsById).toEqual({
      [nextRunId]: expect.objectContaining({
        conversationId: "conversation-1",
        content: "换一个方案",
        phase: "awaiting-send",
      }),
    });
  });

  it("does not bind a run that was cleared during creation", () => {
    const runId = useChatRuntimeStore
      .getState()
      .enqueueNewChat("杭州玩两天");
    const store = useChatRuntimeStore.getState();

    store.removeRun(runId);

    expect(store.bindConversation(runId, "conversation-1")).toBe(false);
    expect(useChatRuntimeStore.getState().runsById).toEqual({});
  });

  it("clears pending work for only the unavailable conversation", () => {
    const store = useChatRuntimeStore.getState();
    store.enqueueConversationMessage("conversation-a", "A");
    store.enqueueConversationMessage("conversation-b", "B");

    store.clearConversation("conversation-a");

    expect(
      Object.values(useChatRuntimeStore.getState().runsById),
    ).toEqual([
      expect.objectContaining({
        conversationId: "conversation-b",
      }),
    ]);
  });

  it("stores an interrupt and moves the run to awaiting-input", () => {
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage("conversation-1", "帮我规划成都三天");
    const store = useChatRuntimeStore.getState();
    const interrupt = {
      id: "budget-interrupt-1",
      reason: "budget_conflict",
      message: "当前方案超出预算。",
      responseSchema: {
        type: "object",
        properties: {
          action: {
            enum: ["raise_budget", "keep_budget", "cancel"],
          },
        },
      },
      metadata: {
        budget: "5000",
        estimated_total: "6200",
      },
    };

    store.claimForSending(runId);
    store.markInterrupted(runId, [interrupt]);

    expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
      phase: "awaiting-input",
      interrupts: [interrupt],
    });
  });

  it("lets only one caller begin resuming an interrupted run", () => {
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage("conversation-1", "帮我规划成都三天");
    const store = useChatRuntimeStore.getState();
    const interrupt = {
      id: "budget-interrupt-1",
      reason: "budget_conflict",
      message: "当前方案超出预算。",
    };

    store.claimForSending(runId);
    store.markInterrupted(runId, [interrupt]);

    expect(
      useChatRuntimeStore.getState().beginResume(runId),
    ).toBe(true);
    expect(
      useChatRuntimeStore.getState().beginResume(runId),
    ).toBe(false);
    expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
      phase: "sending",
      interrupts: [],
    });
  });
});
