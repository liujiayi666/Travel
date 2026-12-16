import type {
  ChatRun,
  ChatRunCommand,
  ChatRunCommandResult,
  ChatToolActivity,
} from "./chatRunState";
import { mapAgUiEvent } from "./runEventMapper";

type ReducerResult = {
  runsById: Record<string, ChatRun>;
  result: ChatRunCommandResult;
};

const runNotFound = (runId: string | null): ChatRunCommandResult => ({
  status: "rejected",
  runId,
  reason: "run-not-found",
});

const invalidTransition = (runId: string | null): ChatRunCommandResult => ({
  status: "rejected",
  runId,
  reason: "invalid-transition",
});

const accepted = (runsById: Record<string, ChatRun>, run: ChatRun | null): ReducerResult => ({
  runsById,
  result: {
    status: "accepted",
    runId: run?.id ?? null,
    run,
  },
});

const acceptedRun = (runsById: Record<string, ChatRun>, run: ChatRun): ReducerResult =>
  accepted(
    {
      ...runsById,
      [run.id]: run,
    },
    run,
  );

const createRun = (runId: string, conversationId: string | null, content: string): ChatRun => ({
  id: runId,
  conversationId,
  content,
  phase: conversationId === null ? "creating-conversation" : "awaiting-send",
  error: null,
  streamingText: "",
  interrupts: [],
  toolActivities: [],
  activeStepLabel: null,
  serverRunId: null,
  agentRunId: null,
  completedExchange: null,
});

const resetSendingRun = (run: ChatRun): ChatRun => ({
  ...run,
  phase: "sending",
  error: null,
  streamingText: "",
  interrupts: [],
  toolActivities: [],
  activeStepLabel: null,
  serverRunId: null,
  agentRunId: null,
  completedExchange: null,
});

const resetCancelledRun = (run: ChatRun): ChatRun => ({
  ...run,
  phase: "cancelled",
  error: null,
  interrupts: [],
  activeStepLabel: null,
});

const resetFailedRun = (run: ChatRun, error: string): ChatRun => ({
  ...run,
  phase: "failed",
  error,
  interrupts: [],
  toolActivities: [],
  activeStepLabel: null,
});

const removeRuns = (
  runsById: Record<string, ChatRun>,
  shouldRemove: (run: ChatRun) => boolean,
): Record<string, ChatRun> =>
  Object.fromEntries(Object.entries(runsById).filter(([, run]) => !shouldRemove(run)));

const appendStreamingText = (run: ChatRun, delta: string): ChatRun => {
  if (delta.length === 0) {
    return run;
  }

  return {
    ...run,
    streamingText: `${run.streamingText}${delta}`,
  };
};

const upsertToolActivity = (run: ChatRun, activity: ChatToolActivity): ChatRun => {
  const existingIndex = run.toolActivities.findIndex((item) => item.callId === activity.callId);

  return {
    ...run,
    toolActivities:
      existingIndex === -1
        ? [...run.toolActivities, activity]
        : run.toolActivities.map((item, index) =>
            index === existingIndex ? { ...item, ...activity } : item,
          ),
  };
};

const markInterrupted = (run: ChatRun, interrupts: ChatRun["interrupts"]): ChatRun => ({
  ...run,
  phase: "awaiting-input",
  error: null,
  streamingText: "",
  interrupts,
  toolActivities: [],
  activeStepLabel: null,
});

const markSyncing = (run: ChatRun): ChatRun => ({
  ...run,
  phase: "syncing-history",
  error: null,
  streamingText: "",
  interrupts: [],
  activeStepLabel: null,
});

const applyEventEffect = (
  runsById: Record<string, ChatRun>,
  run: ChatRun,
  effect: ReturnType<typeof mapAgUiEvent>,
): ReducerResult => {
  switch (effect.kind) {
    case "ignore":
      return accepted(runsById, run);

    case "captureServerRunId":
      return acceptedRun(runsById, {
        ...run,
        serverRunId: effect.serverRunId,
        agentRunId: effect.agentRunId ?? run.agentRunId,
      });

    case "appendStreamingText":
      return acceptedRun(runsById, appendStreamingText(run, effect.delta));

    case "upsertToolActivity":
      return acceptedRun(runsById, upsertToolActivity(run, effect.activity));

    case "setActiveStepLabel":
      return acceptedRun(runsById, { ...run, activeStepLabel: effect.label });

    case "captureCompletedExchange":
      return acceptedRun(runsById, { ...run, completedExchange: effect.messages });

    case "markInterrupted":
      return acceptedRun(runsById, markInterrupted(run, effect.interrupts));

    case "markSyncing":
      return acceptedRun(runsById, markSyncing(run));

    case "markCancelled":
      return acceptedRun(runsById, resetCancelledRun(run));

    case "markFailed":
      return acceptedRun(runsById, resetFailedRun(run, effect.error));
  }
};

const applyAgUiEvent = (
  runsById: Record<string, ChatRun>,
  command: Extract<ChatRunCommand, { type: "applyAgUiEvent" }>,
): ReducerResult => {
  const run = runsById[command.runId];
  if (!run) {
    return { runsById, result: runNotFound(command.runId) };
  }

  if (run.phase !== "sending" && run.phase !== "cancelling") {
    return { runsById, result: invalidTransition(command.runId) };
  }

  const effect = mapAgUiEvent(command.event, {
    conversationId: command.conversationId,
    run,
  });

  if (
    run.phase === "cancelling" &&
    !["ignore", "captureCompletedExchange", "markSyncing", "markCancelled", "markFailed"].includes(
      effect.kind,
    )
  ) {
    return { runsById, result: invalidTransition(command.runId) };
  }

  return applyEventEffect(runsById, run, effect);
};

const reject = (
  runsById: Record<string, ChatRun>,
  result: ChatRunCommandResult,
): ReducerResult => ({ runsById, result });

export const reduceChatRuns = (
  runsById: Record<string, ChatRun>,
  command: ChatRunCommand,
): ReducerResult => {
  switch (command.type) {
    case "enqueueRun": {
      const cleanedRunsById = removeRuns(runsById, (run) =>
        command.conversationId === null
          ? run.conversationId === null && (run.phase === "failed" || run.phase === "cancelled")
          : run.conversationId === command.conversationId &&
            (run.phase === "failed" || run.phase === "cancelled"),
      );
      const run = createRun(command.runId, command.conversationId, command.content);

      return accepted({ ...cleanedRunsById, [run.id]: run }, run);
    }

    case "bindConversation": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase !== "creating-conversation") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, {
        ...run,
        conversationId: command.conversationId,
        phase: "awaiting-send",
      });
    }

    case "claimForSending": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase !== "awaiting-send") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, resetSendingRun(run));
    }

    case "beginResume": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase !== "awaiting-input") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, resetSendingRun(run));
    }

    case "appendStreamingText": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase !== "sending") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, appendStreamingText(run, command.delta));
    }

    case "applyAgUiEvent":
      return applyAgUiEvent(runsById, command);

    case "markSyncing": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase !== "sending") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, markSyncing(run));
    }

    case "markSyncFailed": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase !== "syncing-history") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, {
        ...run,
        phase: "sync-failed",
        error: command.error,
      });
    }

    case "beginSyncRetry": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase !== "sync-failed") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, markSyncing(run));
    }

    case "markFailed": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase === "failed" || run.phase === "cancelled") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, resetFailedRun(run, command.error));
    }

    case "retryFailed": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase !== "failed") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, {
        ...run,
        phase: run.conversationId === null ? "creating-conversation" : "awaiting-send",
        error: null,
        streamingText: "",
        interrupts: [],
        toolActivities: [],
        activeStepLabel: null,
        serverRunId: null,
        agentRunId: null,
        completedExchange: null,
      });
    }

    case "requestCancel": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase === "cancelling" || run.phase === "cancelled" || run.phase === "failed") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, {
        ...run,
        phase: "cancelling",
        error: null,
      });
    }

    case "cancelRun": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      if (run.phase === "cancelled" || run.phase === "failed") {
        return reject(runsById, invalidTransition(command.runId));
      }

      return acceptedRun(runsById, resetCancelledRun(run));
    }

    case "removeRun": {
      const run = runsById[command.runId];
      if (!run) {
        return reject(runsById, runNotFound(command.runId));
      }

      const { [command.runId]: _removed, ...nextRunsById } = runsById;
      return accepted(nextRunsById, run);
    }

    case "clearConversation":
      return accepted(
        removeRuns(runsById, (run) => run.conversationId === command.conversationId),
        null,
      );

    case "clearAll":
      return accepted({}, null);
  }
};
