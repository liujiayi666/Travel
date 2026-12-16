import { useEffect, useEffectEvent } from "react";

import { flattenMessageHistory, useConversationMessages } from "@/data-provider/Conversations";
import { ApiError } from "@/shared/api/client";

export type HistoryState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "ready" }
  | { status: "error"; error: unknown };

export interface UseConversationHistoryOptions {
  userId: string | null;
  conversationId: string | null;
  paused: boolean;
  onAuthRequired?: () => void;
}

export interface UseConversationHistoryResult {
  messages: ReturnType<typeof flattenMessageHistory>;
  historyState: HistoryState;
  retryHistory: () => void;
  hasOlderMessages: boolean;
  isLoadingOlderMessages: boolean;
  olderMessagesError: boolean;
  loadOlderMessages: () => void;
}

export const useConversationHistory = ({
  userId,
  conversationId,
  paused,
  onAuthRequired,
}: UseConversationHistoryOptions): UseConversationHistoryResult => {
  const messagesQuery = useConversationMessages(userId, conversationId, {
    backgroundRefetch: paused ? "paused" : "enabled",
  });

  const handleFailure = useEffectEvent((error: unknown) => {
    if (error instanceof ApiError && error.status === 401) {
      onAuthRequired?.();
    }
  });

  useEffect(() => {
    if (messagesQuery.error) {
      handleFailure(messagesQuery.error);
    }
  }, [messagesQuery.error]);

  return {
    messages: flattenMessageHistory(messagesQuery.data),
    historyState: (!userId || !conversationId
      ? { status: "idle" }
      : messagesQuery.isPending
        ? { status: "loading" }
        : messagesQuery.isError && (messagesQuery.data?.pages.length ?? 0) === 0
          ? { status: "error", error: messagesQuery.error }
          : { status: "ready" }) satisfies HistoryState,
    retryHistory: () => {
      void messagesQuery.refetch();
    },
    hasOlderMessages: messagesQuery.hasNextPage,
    isLoadingOlderMessages: messagesQuery.isFetchingNextPage,
    olderMessagesError: messagesQuery.isFetchNextPageError,
    loadOlderMessages: () => {
      void messagesQuery.fetchNextPage();
    },
  };
};
