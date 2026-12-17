import type {
  BaseEvent,
  Message as AGUIMessage,
  MessagesSnapshotEvent,
  RunErrorEvent,
  RunFinishedEvent,
  RunStartedEvent,
  StepStartedEvent,
  TextMessageContentEvent,
  ToolCallResultEvent,
  ToolCallStartEvent,
} from "@ag-ui/core";

import {
  itineraryPreviewArtifactSchema,
  type ConversationMessageResponse,
} from "@/data-provider/Conversations";

import type { AgUiEventContext, AgUiEventEffect, ChatToolActivity } from "./chatRunState";

const AgUiEventType = {
  RUN_STARTED: "RUN_STARTED",
  TEXT_MESSAGE_CONTENT: "TEXT_MESSAGE_CONTENT",
  TOOL_CALL_START: "TOOL_CALL_START",
  TOOL_CALL_RESULT: "TOOL_CALL_RESULT",
  MESSAGES_SNAPSHOT: "MESSAGES_SNAPSHOT",
  STEP_STARTED: "STEP_STARTED",
  STEP_FINISHED: "STEP_FINISHED",
  RUN_FINISHED: "RUN_FINISHED",
  RUN_ERROR: "RUN_ERROR",
} as const;

const metadataRecord = (value: unknown): Record<string, unknown> => {
  if (typeof value !== "object" || value === null) {
    return {};
  }

  return value as Record<string, unknown>;
};

const toConversationMessage = (message: AGUIMessage): ConversationMessageResponse | null => {
  if (
    (message.role !== "user" && message.role !== "assistant") ||
    typeof message.content !== "string"
  ) {
    return null;
  }

  const metadata = metadataRecord(message.metadata);
  const conversationId = metadata.conversationId;
  const createdAt = metadata.createdAt;
  const status = metadata.status === "cancelled" ? "cancelled" : "completed";
  const artifactResult =
    metadata.artifact === undefined || metadata.artifact === null
      ? null
      : itineraryPreviewArtifactSchema.safeParse(metadata.artifact);

  if (typeof conversationId !== "string" || typeof createdAt !== "string") {
    return null;
  }

  return {
    id: message.id,
    conversationId,
    role: message.role,
    content: message.content,
    status,
    artifact: artifactResult?.success ? artifactResult.data : null,
    createdAt,
  };
};

const toolStartEffect = (event: ToolCallStartEvent): AgUiEventEffect => {
  const metadata = metadataRecord(event.metadata);

  return {
    kind: "upsertToolActivity",
    activity: {
      callId: event.toolCallId,
      step: typeof metadata.step === "number" ? metadata.step : 0,
      toolName: event.toolCallName,
      status: "started",
      errorCode: null,
    },
  };
};

const toolResultEffect = (event: ToolCallResultEvent): AgUiEventEffect => {
  const metadata = metadataRecord(event.metadata);
  const failed = metadata.status === "error";
  const activity: ChatToolActivity = {
    callId: event.toolCallId,
    step: typeof metadata.step === "number" ? metadata.step : 0,
    toolName: typeof metadata.toolName === "string" ? metadata.toolName : "tool",
    status: failed ? "failed" : "success",
    errorCode: failed && typeof metadata.errorCode === "string" ? metadata.errorCode : null,
    durationMs: typeof metadata.durationMs === "number" ? metadata.durationMs : undefined,
    phase: failed ? "execution" : undefined,
  };

  return { kind: "upsertToolActivity", activity };
};

const completedExchangeEffect = (event: MessagesSnapshotEvent): AgUiEventEffect => {
  const messages = event.messages
    .map(toConversationMessage)
    .filter((message): message is ConversationMessageResponse => message !== null);
  const userMessage = messages.at(-2);
  const assistantMessage = messages.at(-1);

  if (userMessage?.role !== "user" || assistantMessage?.role !== "assistant") {
    return { kind: "ignore" };
  }

  return {
    kind: "captureCompletedExchange",
    messages: [userMessage, assistantMessage] as const,
  };
};

export const mapAgUiEvent = (event: BaseEvent, context: AgUiEventContext): AgUiEventEffect => {
  switch (event.type) {
    case AgUiEventType.RUN_STARTED: {
      const runStartedEvent = event as RunStartedEvent;
      if (runStartedEvent.threadId !== context.conversationId) {
        return {
          kind: "markFailed",
          error: "The stream returned an unexpected conversation.",
        };
      }

      return {
        kind: "captureServerRunId",
        serverRunId: runStartedEvent.runId,
        agentRunId:
          typeof metadataRecord(runStartedEvent.metadata).agentRunId === "string"
            ? (metadataRecord(runStartedEvent.metadata).agentRunId as string)
            : undefined,
      };
    }

    case AgUiEventType.TEXT_MESSAGE_CONTENT:
      return {
        kind: "appendStreamingText",
        delta: (event as TextMessageContentEvent).delta,
      };

    case AgUiEventType.TOOL_CALL_START:
      return toolStartEffect(event as ToolCallStartEvent);

    case AgUiEventType.TOOL_CALL_RESULT:
      return toolResultEffect(event as ToolCallResultEvent);

    case AgUiEventType.MESSAGES_SNAPSHOT: {
      const snapshotEvent = event as MessagesSnapshotEvent;
      if (snapshotEvent.metadata?.source !== "conversation-service") {
        return { kind: "ignore" };
      }

      return completedExchangeEffect(snapshotEvent);
    }

    case AgUiEventType.STEP_STARTED: {
      const stepEvent = event as StepStartedEvent;
      return {
        kind: "setActiveStepLabel",
        label:
          typeof stepEvent.metadata?.label === "string" ? stepEvent.metadata.label : "Working…",
      };
    }

    case AgUiEventType.STEP_FINISHED:
      return { kind: "setActiveStepLabel", label: null };

    case AgUiEventType.RUN_FINISHED: {
      const runFinishedEvent = event as RunFinishedEvent;
      if (context.run.serverRunId === null) {
        return {
          kind: "markFailed",
          error: "The response completed before streaming started.",
        };
      }

      if (runFinishedEvent.outcome?.type === "interrupt") {
        return {
          kind: "markInterrupted",
          interrupts: runFinishedEvent.outcome.interrupts,
        };
      }

      if (runFinishedEvent.outcome?.type === "cancelled") {
        return { kind: "markCancelled" };
      }

      return { kind: "markSyncing" };
    }

    case AgUiEventType.RUN_ERROR:
      return {
        kind: "markFailed",
        error: (event as RunErrorEvent).message,
      };

    default:
      return { kind: "ignore" };
  }
};
