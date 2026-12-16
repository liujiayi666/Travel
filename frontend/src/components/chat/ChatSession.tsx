import {
  useEffect,
  useEffectEvent,
  useRef,
  type ComponentProps,
} from "react";

import type { AuthState } from "@/components/auth";
import { useChatDraft } from "@/components/chat/draft";
import { useChatRuntime } from "@/hooks/chat";
import { ChatHeader } from "./ChatHeader";
import { ChatLayout } from "./ChatLayout";
import { BudgetConflictCard } from "./BudgetConflictCard";
import {
  Composer,
  type ComposerActions,
  type ComposerPhase,
  type ComposerState,
} from "./Composer";
import {
  Conversation,
  type OlderMessagesState,
} from "./Conversation";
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
  const runtime = useChatRuntime(currentUserId, conversationId, onAuthRequired);
  const restoredRunIdRef = useRef<string | null>(null);
  const failedRunId = runtime.run?.phase === "failed" ? runtime.run.id : null;
  const failedRunContent = runtime.run?.phase === "failed" ? runtime.run.content : null;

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
  if (runtime.run && runtime.run.phase !== "syncing-history") {
    pendingMessages.push({
      role: "user",
      content: runtime.run.content,
    });
    if (runtime.streamingText.length > 0) {
      pendingMessages.push({
        role: "assistant",
        content: runtime.streamingText,
      });
    }
  }
  const visibleMessages = [...runtime.messages, ...pendingMessages];
  const interruptPrompt =
    runtime.isAwaitingInput && runtime.interrupts?.length
      ? runtime.interrupts.map((interrupt) => (
          <BudgetConflictCard
            key={interrupt.id}
            interrupt={interrupt}
            onResolve={runtime.resumeInterrupt}
          />
        ))
      : null;
  const olderMessages: OlderMessagesState = !runtime.hasOlderMessages
    ? { status: "unavailable" }
    : runtime.isLoadingOlderMessages
      ? { status: "loading", load: runtime.loadOlderMessages }
      : runtime.olderMessagesError
        ? { status: "error", load: runtime.loadOlderMessages }
        : { status: "ready", load: runtime.loadOlderMessages };
  const latestToolActivity = runtime.run?.toolActivities?.at(-1);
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
  const activeStatus = runtime.run?.activeStepLabel ?? toolStatus;
  const historyError = invalidConversationId || runtime.historyState.status === "error";
  const sendError = runtime.error;
  const errorTitle = runtime.syncFailed
    ? "Your message was sent, but the conversation did not refresh."
    : runtime.error
      ? "Message not sent. Your draft is restored so you can edit and try again."
      : "We could not load this conversation.";
  const showWelcome =
    conversationId === null &&
    visibleMessages.length === 0 &&
    runtime.historyState.status !== "loading" &&
    runtime.historyState.status !== "error" &&
    !sendError;

  const composerPhase: ComposerPhase =
    auth.status === "checking"
      ? "checking"
      : auth.status === "error"
        ? "error"
        : runtime.historyState.status === "loading"
          ? "checking"
          : runtime.historyState.status === "error"
            ? "error"
            : runtime.syncFailed
              ? "error"
                : runtime.isSending || runtime.isAwaitingInput
                ? "sending"
                : "ready";

  const submit = async (input: string) => {
    const content = input.trim();
    if (content.length === 0 || runtime.isBusy) {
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
      const accepted = await runtime.submitMessage(content);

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
    isSending: runtime.isSending && runtime.streamingText.length === 0,
    toolStatus: activeStatus,
    interruptPrompt,
    sendError,
    errorTitle,
    onRetry: runtime.syncFailed ? runtime.retrySync : undefined,
    historyError,
    onRetryHistory:
      invalidConversationId
        ? undefined
        : () => {
            void runtime.retryHistory();
          },
    showWelcome,
  };
  const composerState: ComposerState = {
    draft,
    phase: composerPhase,
    canStop: runtime.run?.phase === "sending",
  };
  const composerActions: ComposerActions = {
    changeDraft,
    submit,
    stop: runtime.stop,
  };

  return (
    <ChatLayout
      variant={showWelcome ? "empty" : "conversation"}
      header={
        <ChatHeader
          title={title}
          leadingAction={<MobileNavigationToggle />}
        />
      }
    >
      <Conversation
        key={conversationId ?? "new-chat"}
        {...conversationState}
      />
      <Composer state={composerState} actions={composerActions} />
    </ChatLayout>
  );
};
