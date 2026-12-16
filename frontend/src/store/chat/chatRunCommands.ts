import type { BaseEvent } from "@ag-ui/core";

import type { ChatRunCommand } from "./chatRunState";

export const enqueueRun = (input: {
  runId: string;
  conversationId: string | null;
  content: string;
}): ChatRunCommand => ({
  type: "enqueueRun",
  ...input,
});

export const bindConversation = (input: {
  runId: string;
  conversationId: string;
}): ChatRunCommand => ({
  type: "bindConversation",
  ...input,
});

export const claimForSending = (runId: string): ChatRunCommand => ({
  type: "claimForSending",
  runId,
});

export const beginResume = (runId: string): ChatRunCommand => ({
  type: "beginResume",
  runId,
});

export const appendStreamingText = (input: { runId: string; delta: string }): ChatRunCommand => ({
  type: "appendStreamingText",
  ...input,
});

export const applyAgUiEvent = (input: {
  runId: string;
  event: BaseEvent;
  conversationId: string;
}): ChatRunCommand => ({
  type: "applyAgUiEvent",
  ...input,
});

export const markSyncing = (runId: string): ChatRunCommand => ({
  type: "markSyncing",
  runId,
});

export const markSyncFailed = (input: { runId: string; error: string }): ChatRunCommand => ({
  type: "markSyncFailed",
  ...input,
});

export const beginSyncRetry = (runId: string): ChatRunCommand => ({
  type: "beginSyncRetry",
  runId,
});

export const markFailed = (input: { runId: string; error: string }): ChatRunCommand => ({
  type: "markFailed",
  ...input,
});

export const retryFailed = (runId: string): ChatRunCommand => ({
  type: "retryFailed",
  runId,
});

export const requestCancel = (runId: string): ChatRunCommand => ({
  type: "requestCancel",
  runId,
});

export const cancelRun = (runId: string): ChatRunCommand => ({
  type: "cancelRun",
  runId,
});

export const removeRun = (runId: string): ChatRunCommand => ({
  type: "removeRun",
  runId,
});

export const clearConversation = (conversationId: string | null): ChatRunCommand => ({
  type: "clearConversation",
  conversationId,
});

export const clearAll = (): ChatRunCommand => ({
  type: "clearAll",
});
