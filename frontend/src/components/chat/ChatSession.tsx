import { useEffect, useEffectEvent, useRef, type ComponentProps } from "react";

import type { AuthState } from "@/components/auth";
import { useChatDraft } from "@/components/chat/draft";
import { useAgentChat, useConversationHistory, useConversationLauncher } from "@/hooks/chat";
import { ChatHeader } from "./ChatHeader";
import { ChatLayout } from "./ChatLayout";
import { BudgetConflictCard } from "./BudgetConflictCard";
import { Composer, type ComposerActions, type ComposerPhase, type ComposerState } from "./Composer";
import { Conversation, type OlderMessagesState } from "./Conversation";
import { MobileNavigationToggle } from "./MobileNavigationToggle";
import type { ChatMessage } from "./types";

interface ChatSessionProps {
  conversationId: string | null;
  invalidConversationId?: boolean;
  title?: string;
  auth: AuthState;
  onAuthRequired: () => void;
}

export const ChatSession = ({
  conversationId,
  invalidConversationId = false,
  title = "Travel Copilot",
  auth,
  onAuthRequired,
}: ChatSessionProps) => {
  const currentUserId = auth.status === "authenticated" ? auth.user.id : null;
  const { draft, changeDraft } = useChatDraft(conversationId ?? "new-chat");
  const launcher = useConversationLauncher({ userId: currentUserId });
  const agent = useAgentChat({
    userId: currentUserId,
    conversationId,
    launcher,
    onAuthRequired,
  });
  const history = useConversationHistory({
    userId: currentUserId,
    conversationId,
    paused: agent.isBusy,
    onAuthRequired,
  });
  const restoredRunIdRef = useRef<string | null>(null);
  const failedRunId = agent.runStatus.kind === "failed" ? agent.runStatus.runId : null;
  const failedRunContent = agent.runStatus.kind === "failed" ? agent.runStatus.content : null;

  const restoreDraft = useEffectEvent((content: string) => {
    changeDraft(content);
  });

  useEffect(() => {
    if (
      failedRunId === null ||
      failedRunContent === null ||
      restoredRunIdRef.current === failedRunId
    ) {
      return;
    }

    restoredRunIdRef.current = failedRunId;
    restoreDraft(failedRunContent);
  }, [failedRunContent, failedRunId]);

  const pendingMessages: ChatMessage[] = [];
  if (agent.runStatus.kind !== "idle" && agent.runStatus.kind !== "syncing-history") {
    pendingMessages.push({
      role: "user",
      content: agent.runStatus.content,
    });
    const streamingText =
      agent.runStatus.kind === "sending" ||
      agent.runStatus.kind === "cancelling" ||
      agent.runStatus.kind === "cancelled" ||
      agent.runStatus.kind === "failed"
        ? agent.runStatus.streamingText
        : "";
    if (streamingText.length > 0) {
      pendingMessages.push({
        role: "assistant",
        content: streamingText,
      });
    }
  }
  const visibleMessages = [...history.messages, ...pendingMessages];
  const interruptPrompt =
    agent.isAwaitingInput && agent.runStatus.kind === "awaiting-input"
      ? agent.runStatus.interrupts.map((interrupt) => (
          <BudgetConflictCard
            key={interrupt.id}
            interrupt={interrupt}
            onResolve={(interruptId, status, payload) =>
              agent.resumeInterrupt({ interruptId, status, payload })
            }
          />
        ))
      : null;
  const olderMessages: OlderMessagesState = !history.hasOlderMessages
    ? { status: "unavailable" }
    : history.isLoadingOlderMessages
      ? { status: "loading", load: history.loadOlderMessages }
      : history.olderMessagesError
        ? { status: "error", load: history.loadOlderMessages }
        : { status: "ready", load: history.loadOlderMessages };
  const latestToolActivity =
    agent.runStatus.kind === "sending" || agent.runStatus.kind === "cancelling"
      ? agent.runStatus.toolActivities.at(-1)
      : undefined;
  const toolStatus =
    latestToolActivity?.status === "started"
      ? `Using ${latestToolActivity.toolName}…`
      : latestToolActivity?.status === "success"
        ? `Used ${latestToolActivity.toolName}. Preparing the answer…`
        : latestToolActivity?.status === "error"
          ? `${latestToolActivity.toolName} returned no usable data. Preparing a fallback…`
          : latestToolActivity?.status === "failed"
            ? `${latestToolActivity.toolName} failed.`
            : null;
  const activeStatus =
    agent.runStatus.kind === "cancelling"
      ? "Stopping…"
      : ((agent.runStatus.kind === "sending" ? agent.runStatus.activeStepLabel : null) ??
        toolStatus);
  const historyError = invalidConversationId || history.historyState.status === "error";
  const sendError =
    agent.runStatus.kind === "failed" || agent.runStatus.kind === "sync-failed"
      ? agent.runStatus.error
      : null;
  const errorTitle = agent.syncFailed
    ? "Your message was sent, but the conversation did not refresh."
    : sendError
      ? "Message not sent. Your draft is restored so you can edit and try again."
      : "We could not load this conversation.";
  const showWelcome =
    conversationId === null &&
    visibleMessages.length === 0 &&
    history.historyState.status !== "loading" &&
    history.historyState.status !== "error" &&
    !sendError;

  const composerPhase: ComposerPhase =
    auth.status === "checking"
      ? "checking"
      : auth.status === "error"
        ? "error"
        : history.historyState.status === "loading"
          ? "checking"
          : history.historyState.status === "error"
            ? "error"
            : agent.syncFailed
              ? "error"
              : agent.isSending || agent.isAwaitingInput
                ? "sending"
                : "ready";

  const submit = async (input: string) => {
    const content = input.trim();
    if (content.length === 0 || agent.isBusy) {
      return;
    }

    if (auth.status === "anonymous") {
      onAuthRequired();
      return;
    }
    if (auth.status !== "authenticated") {
      return;
    }

    changeDraft("");

    try {
      const accepted = await agent.submitMessage(content);

      if (!accepted) {
        changeDraft(content);
      }
    } catch {
      changeDraft(content);
    }
  };

  const conversationState: ComponentProps<typeof Conversation> = {
    auth,
    messages: visibleMessages,
    olderMessages,
    isSending:
      agent.isSending &&
      (agent.runStatus.kind !== "sending" || agent.runStatus.streamingText.length === 0),
    toolStatus: activeStatus,
    interruptPrompt,
    sendError,
    errorTitle,
    onRetry: agent.syncFailed ? agent.retrySync : undefined,
    historyError,
    onRetryHistory: invalidConversationId
      ? undefined
      : () => {
          void history.retryHistory();
        },
    showWelcome,
  };
  const composerState: ComposerState = {
    draft,
    phase: composerPhase,
    canStop: agent.runStatus.kind === "sending" && agent.runStatus.agentRunId !== null,
  };
  const composerActions: ComposerActions = {
    changeDraft,
    submit,
    stop: () => {
      void agent.cancelRun();
    },
  };

  return (
    <ChatLayout
      variant={showWelcome ? "empty" : "conversation"}
      header={<ChatHeader title={title} leadingAction={<MobileNavigationToggle />} />}
    >
      <Conversation key={conversationId ?? "new-chat"} {...conversationState} />
      <Composer state={composerState} actions={composerActions} />
    </ChatLayout>
  );
};
