import type { BaseEvent, Interrupt as AGUIInterrupt } from "@ag-ui/core";

import type { ConversationMessageResponse } from "@/data-provider/Conversations";

export type ChatRunPhase =
  | "creating-conversation"
  | "awaiting-send"
  | "sending"
  | "cancelling"
  | "awaiting-input"
  | "syncing-history"
  | "sync-failed"
  | "cancelled"
  | "failed";

export type CancellableChatRunPhase = Exclude<ChatRunPhase, "cancelling" | "cancelled" | "failed">;

export interface ChatToolActivity {
  callId: string;
  step: number;
  toolName: string;
  status: "started" | "success" | "error" | "failed";
  errorCode?: string | null;
  durationMs?: number;
  phase?: "validation" | "execution";
}

export interface ChatRun {
  id: string;
  conversationId: string | null;
  content: string;
  phase: ChatRunPhase;
  error: string | null;
  streamingText: string;
  interrupts: AGUIInterrupt[];
  toolActivities: ChatToolActivity[];
  activeStepLabel: string | null;
  serverRunId: string | null;
  agentRunId: string | null;
  completedExchange: readonly [ConversationMessageResponse, ConversationMessageResponse] | null;
}

export interface ChatRuntimeState {
  runsById: Record<string, ChatRun>;
}

export type AgentRunStatus =
  | { kind: "idle" }
  | { kind: "creating-conversation"; runId: string; content: string }
  | { kind: "awaiting-send"; runId: string; content: string }
  | {
      kind: "sending";
      runId: string;
      content: string;
      streamingText: string;
      toolActivities: ChatToolActivity[];
      activeStepLabel: string | null;
      agentRunId: string | null;
    }
  | {
      kind: "cancelling";
      runId: string;
      content: string;
      streamingText: string;
      toolActivities: ChatToolActivity[];
      activeStepLabel: string | null;
      agentRunId: string | null;
    }
  | {
      kind: "awaiting-input";
      runId: string;
      content: string;
      interrupts: AGUIInterrupt[];
    }
  | { kind: "syncing-history"; runId: string; content: string }
  | { kind: "sync-failed"; runId: string; content: string; error: string }
  | {
      kind: "cancelled";
      runId: string;
      content: string;
      streamingText: string;
    }
  | {
      kind: "failed";
      runId: string;
      content: string;
      streamingText: string;
      error: string;
    };

export type ChatRunCommand =
  | { type: "enqueueRun"; runId: string; conversationId: string | null; content: string }
  | { type: "bindConversation"; runId: string; conversationId: string }
  | { type: "claimForSending"; runId: string }
  | { type: "beginResume"; runId: string }
  | { type: "appendStreamingText"; runId: string; delta: string }
  | { type: "applyAgUiEvent"; runId: string; event: BaseEvent; conversationId: string }
  | { type: "requestCancel"; runId: string }
  | { type: "markSyncing"; runId: string }
  | { type: "markSyncFailed"; runId: string; error: string }
  | { type: "beginSyncRetry"; runId: string }
  | { type: "markFailed"; runId: string; error: string }
  | { type: "retryFailed"; runId: string }
  | { type: "cancelRun"; runId: string }
  | { type: "removeRun"; runId: string }
  | { type: "clearConversation"; conversationId: string | null }
  | { type: "clearAll" };

export type ChatRunRejectReason = "run-not-found" | "invalid-transition";

export type ChatRunCommandResult =
  | { status: "accepted"; runId: string | null; run: ChatRun | null }
  | {
      status: "rejected";
      runId: string | null;
      reason: ChatRunRejectReason;
    };

export type AgUiEventContext = {
  conversationId: string;
  run: ChatRun;
};

export type AgUiEventEffect =
  | { kind: "ignore" }
  | { kind: "captureServerRunId"; serverRunId: string; agentRunId?: string }
  | { kind: "appendStreamingText"; delta: string }
  | { kind: "upsertToolActivity"; activity: ChatToolActivity }
  | { kind: "setActiveStepLabel"; label: string | null }
  | {
      kind: "captureCompletedExchange";
      messages: readonly [ConversationMessageResponse, ConversationMessageResponse];
    }
  | { kind: "markInterrupted"; interrupts: AGUIInterrupt[] }
  | { kind: "markSyncing" }
  | { kind: "markCancelled" }
  | { kind: "markFailed"; error: string };

export const isCancellableChatRunPhase = (phase: ChatRunPhase): phase is CancellableChatRunPhase =>
  phase !== "cancelling" && phase !== "cancelled" && phase !== "failed";
