import type { useQueryClient } from "@tanstack/react-query";

import {
  conversationKeys,
  flattenMessageHistory,
  mergeCompletedExchange,
  type ConversationMessageResponse,
  type MessageHistoryCache,
} from "@/data-provider/Conversations";
import { ApiError } from "@/shared/api/client";
import { markSyncFailed, removeRun, useChatRuntimeStore, type ChatRun } from "@/store/chat";
import { releaseRunAbortController } from "./runAbortControllers";

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.status === 401;

const getErrorMessage = (error: unknown, fallback: string) =>
  error instanceof Error ? error.message : fallback;

type ChatRunCommand = Parameters<ReturnType<typeof useChatRuntimeStore.getState>["dispatch"]>[0];

const dispatch = (command: ChatRunCommand) => useChatRuntimeStore.getState().dispatch(command);

type SyncDependencies = {
  queryClient: ReturnType<typeof useQueryClient>;
  userId: string | null;
  onAuthRequired: () => void;
};

export const applyCompletedExchange = async (
  pendingRun: ChatRun,
  completedMessages: readonly [ConversationMessageResponse, ConversationMessageResponse],
  { queryClient, userId, onAuthRequired }: SyncDependencies,
): Promise<void> => {
  if (!pendingRun.conversationId) {
    return;
  }

  if (
    completedMessages[0].conversationId !== pendingRun.conversationId ||
    completedMessages[1].conversationId !== pendingRun.conversationId
  ) {
    dispatch(
      markSyncFailed({
        runId: pendingRun.id,
        error: "The message was sent, but the returned messages did not match this conversation.",
      }),
    );
    return;
  }

  const queryKey = conversationKeys.messages(userId ?? "anonymous", pendingRun.conversationId);

  try {
    await queryClient.cancelQueries({ queryKey });
    const currentRun = useChatRuntimeStore.getState().runsById[pendingRun.id];
    if (currentRun?.phase !== "syncing-history") {
      return;
    }

    queryClient.setQueryData<MessageHistoryCache>(queryKey, (cache) =>
      mergeCompletedExchange(cache, completedMessages),
    );
    void queryClient.invalidateQueries({
      queryKey: conversationKeys.lists(userId ?? "anonymous"),
    });
    const removed = dispatch(removeRun(pendingRun.id));
    if (removed.status === "accepted") {
      releaseRunAbortController(pendingRun.id);
    }
  } catch (error) {
    if (!useChatRuntimeStore.getState().runsById[pendingRun.id]) {
      return;
    }

    dispatch(
      markSyncFailed({
        runId: pendingRun.id,
        error: isUnauthorized(error)
          ? "Please sign in again."
          : getErrorMessage(
              error,
              "The message was sent, but the conversation could not be updated.",
            ),
      }),
    );

    if (isUnauthorized(error)) {
      onAuthRequired();
    }
  }
};

export const synchronizePendingRun = async (
  pendingRun: ChatRun,
  { queryClient, userId, onAuthRequired }: SyncDependencies,
): Promise<void> => {
  if (!pendingRun.conversationId) {
    return;
  }

  const currentRun = useChatRuntimeStore.getState().runsById[pendingRun.id];
  if (currentRun?.phase !== "syncing-history") {
    return;
  }

  const queryKey = conversationKeys.messages(userId ?? "anonymous", pendingRun.conversationId);

  try {
    await queryClient.invalidateQueries({ queryKey }, { throwOnError: true });
    const syncedMessages = flattenMessageHistory(
      queryClient.getQueryData<MessageHistoryCache>(queryKey),
    );
    const completedExchangeSaved = syncedMessages.some(
      (message, index) =>
        message.role === "user" &&
        message.content === pendingRun.content &&
        syncedMessages[index + 1]?.role === "assistant",
    );

    if (!completedExchangeSaved) {
      dispatch(
        markSyncFailed({
          runId: pendingRun.id,
          error: "The response finished, but its messages were not saved.",
        }),
      );
      return;
    }

    void queryClient.invalidateQueries({
      queryKey: conversationKeys.lists(userId ?? "anonymous"),
    });
    const removed = dispatch(removeRun(pendingRun.id));
    if (removed.status === "accepted") {
      releaseRunAbortController(pendingRun.id);
    }
  } catch (error) {
    if (!useChatRuntimeStore.getState().runsById[pendingRun.id]) {
      return;
    }

    dispatch(
      markSyncFailed({
        runId: pendingRun.id,
        error: isUnauthorized(error)
          ? "Please sign in again."
          : getErrorMessage(error, "The message was sent, but the conversation could not refresh."),
      }),
    );

    if (isUnauthorized(error)) {
      onAuthRequired();
    }
  }
};
