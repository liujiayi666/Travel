import type { AgentRunStatus, ChatRun } from "./chatRunState";

const isActiveRun = (run: ChatRun) => run.phase !== "failed" && run.phase !== "cancelled";

export const findRunForConversation = (
  runsById: Record<string, ChatRun>,
  conversationId: string | null,
): ChatRun | undefined => {
  const matchingRuns = Object.values(runsById).filter(
    (run) => run.conversationId === conversationId,
  );

  return matchingRuns.find(isActiveRun) ?? matchingRuns.at(-1);
};

export const toAgentRunStatus = (run: ChatRun | undefined): AgentRunStatus => {
  if (!run) {
    return { kind: "idle" };
  }

  switch (run.phase) {
    case "creating-conversation":
      return {
        kind: "creating-conversation",
        runId: run.id,
        content: run.content,
      };

    case "awaiting-send":
      return {
        kind: "awaiting-send",
        runId: run.id,
        content: run.content,
      };

    case "sending":
      return {
        kind: "sending",
        runId: run.id,
        content: run.content,
        streamingText: run.streamingText,
        toolActivities: run.toolActivities,
        activeStepLabel: run.activeStepLabel,
        agentRunId: run.agentRunId,
      };

    case "cancelling":
      return {
        kind: "cancelling",
        runId: run.id,
        content: run.content,
        streamingText: run.streamingText,
        toolActivities: run.toolActivities,
        activeStepLabel: run.activeStepLabel,
        agentRunId: run.agentRunId,
      };

    case "awaiting-input":
      return {
        kind: "awaiting-input",
        runId: run.id,
        content: run.content,
        interrupts: run.interrupts,
      };

    case "syncing-history":
      return {
        kind: "syncing-history",
        runId: run.id,
        content: run.content,
      };

    case "sync-failed":
      return {
        kind: "sync-failed",
        runId: run.id,
        content: run.content,
        error: run.error ?? "The response finished, but its messages were not saved.",
      };

    case "cancelled":
      return {
        kind: "cancelled",
        runId: run.id,
        content: run.content,
        streamingText: run.streamingText,
      };

    case "failed":
      return {
        kind: "failed",
        runId: run.id,
        content: run.content,
        streamingText: run.streamingText,
        error: run.error ?? "The message could not be sent.",
      };
  }
};
