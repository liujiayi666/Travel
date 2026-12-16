import { useEffect, useEffectEvent, useRef } from "react";
import type {
  BaseEvent,
  Message as AGUIMessage,
  MessagesSnapshotEvent,
  ResumeEntry,
  RunErrorEvent,
  RunFinishedEvent,
  RunStartedEvent,
  StepStartedEvent,
  TextMessageContentEvent,
  ToolCallResultEvent,
  ToolCallStartEvent,
} from "@ag-ui/core";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import {
  useConversationMessages,
  conversationKeys,
  flattenMessageHistory,
  mergeCompletedExchange,
  type MessageHistoryCache,
  useCreateConversationMutation,
  type ConversationMessageResponse,
} from "@/data-provider/Conversations";
import { useChatRuntimeStore, type ChatRun } from "@/store/chat";
import { ApiError } from "@/shared/api/client";
import { streamMessage } from "@/data-provider/Conversations/requests";
import {
  abortRunStream,
  createRunStreamController,
  flushRunStreamText,
  releaseRunStreamController,
} from "./runStreamControllers";
import { createStreamingTextBuffer } from "./streamingTextBuffer";

const isActivePhase = (run: ChatRun) => run.phase !== "failed" && run.phase !== "cancelled";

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

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.status === 401;

const isNotFound = (error: unknown) => error instanceof ApiError && error.status === 404;

const getRuntimeErrorMessage = (error: unknown, fallback: string) =>
  error instanceof Error ? error.message : fallback;

const BUSY_RETRY_DELAYS_MS = [150, 300, 600] as const;

const isConversationBusy = (error: unknown) => {
  if (
    typeof error === "object" &&
    error !== null &&
    "status" in error &&
    error.status === 409
  ) {
    return true;
  }

  return (
    error instanceof Error &&
    error.message.includes("Conversation is busy")
  );
};

const wait = (milliseconds: number) =>
  new Promise<void>((resolve) => {
    window.setTimeout(resolve, milliseconds);
  });

const findRunForConversation = (runs: Record<string, ChatRun>, conversationId: string | null) => {
  const matchingRuns = Object.values(runs).filter((run) => run.conversationId === conversationId);

  return matchingRuns.find(isActivePhase) ?? matchingRuns.at(-1);
};

const toConversationMessage = (
  message: AGUIMessage,
): ConversationMessageResponse | null => {
  if (
    (message.role !== "user" && message.role !== "assistant") ||
    typeof message.content !== "string"
  ) {
    return null;
  }

  const conversationId = message.metadata?.conversationId;
  const createdAt = message.metadata?.createdAt;

  if (typeof conversationId !== "string" || typeof createdAt !== "string") {
    return null;
  }

  return {
    id: message.id,
    conversationId,
    role: message.role,
    content: message.content,
    createdAt,
  };
};

export type HistoryState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "ready" }
  | { status: "error"; error: unknown };

export const useChatRuntime = (
  userId: string | null,
  conversationId: string | null,
  onAuthRequired: () => void,
) => {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const createMutation = useCreateConversationMutation();
  const mountedRef = useRef(false);

  const run = useChatRuntimeStore((state) =>
    userId ? findRunForConversation(state.runsById, conversationId) : undefined,
  );
  const messagesQuery = useConversationMessages(
    userId,
    conversationId,
    {
      backgroundRefetch:
        run && isActivePhase(run) ? "paused" : "enabled",
    },
  );

  const applyCompletedExchange = async (
    pendingRun: ChatRun,
    completedMessages: readonly [
      ConversationMessageResponse,
      ConversationMessageResponse,
    ],
  ) => {
    if (!pendingRun.conversationId) {
      return;
    }

    if (
      completedMessages[0].conversationId !== pendingRun.conversationId ||
      completedMessages[1].conversationId !== pendingRun.conversationId
    ) {
      useChatRuntimeStore
        .getState()
        .markSyncFailed(
          pendingRun.id,
          "The message was sent, but the returned messages did not match this conversation.",
        );
      return;
    }

    try {
      const queryKey = conversationKeys.messages(
        userId ?? "anonymous",
        pendingRun.conversationId,
      );
      await queryClient.cancelQueries({ queryKey });

      const currentRun = useChatRuntimeStore.getState().runsById[pendingRun.id];
      if (!currentRun || currentRun.phase !== "syncing-history") {
        return;
      }

      queryClient.setQueryData<MessageHistoryCache>(queryKey, (cache) =>
        mergeCompletedExchange(cache, completedMessages),
      );
      void queryClient.invalidateQueries({
        queryKey: conversationKeys.lists(userId ?? "anonymous"),
      });
      useChatRuntimeStore.getState().removeRun(pendingRun.id);
    } catch (error) {
      const runStillExists = Boolean(
        useChatRuntimeStore.getState().runsById[pendingRun.id],
      );
      if (!runStillExists) {
        return;
      }

      const message = isUnauthorized(error)
        ? "Please sign in again."
        : getRuntimeErrorMessage(
            error,
            "The message was sent, but the conversation could not be updated.",
          );

      useChatRuntimeStore.getState().markSyncFailed(pendingRun.id, message);

      if (isUnauthorized(error)) {
        onAuthRequired();
      }
    }
  };

  const synchronizePendingRun = async (pendingRun: ChatRun) => {
    if (!pendingRun.conversationId) {
      return;
    }

    const currentRun = useChatRuntimeStore.getState().runsById[pendingRun.id];
    if (!currentRun || currentRun.phase !== "syncing-history") {
      return;
    }

    try {
      const queryKey = conversationKeys.messages(
        userId ?? "anonymous",
        pendingRun.conversationId,
      );
      await queryClient.invalidateQueries(
        {
          queryKey,
        },
        { throwOnError: true },
      );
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
        useChatRuntimeStore
          .getState()
          .markSyncFailed(
            pendingRun.id,
            "The response finished, but its messages were not saved.",
          );
        return;
      }
      void queryClient.invalidateQueries({
        queryKey: conversationKeys.lists(userId ?? "anonymous"),
      });
      useChatRuntimeStore.getState().removeRun(pendingRun.id);
    } catch (error) {
      const runStillExists = Boolean(useChatRuntimeStore.getState().runsById[pendingRun.id]);
      if (!runStillExists) {
        return;
      }

      const message = isUnauthorized(error)
        ? "Please sign in again."
        : getRuntimeErrorMessage(
            error,
            "The message was sent, but the conversation could not refresh.",
          );

      useChatRuntimeStore.getState().markSyncFailed(pendingRun.id, message);

      if (isUnauthorized(error)) {
        onAuthRequired();
      }
    }
  };

  const deliverPendingRun = async (
    pendingRun: ChatRun,
    resumeEntry?: ResumeEntry,
  ) => {
    if (!pendingRun.conversationId) {
      return;
    }

    const activeConversationId = pendingRun.conversationId;

    await queryClient.cancelQueries({
      queryKey: conversationKeys.messages(
        userId ?? "anonymous",
        activeConversationId,
      ),
    });

    const streamState: {
      serverRunId: string | null;
      terminalEvent: BaseEvent | null;
      completedMessages:
        | readonly [ConversationMessageResponse, ConversationMessageResponse]
        | null;
      streamError: unknown;
    } = {
      serverRunId: null,
      terminalEvent: null,
      completedMessages: null,
      streamError: null,
    };
    const streamingTextBuffer = createStreamingTextBuffer((text) => {
      const currentRun = useChatRuntimeStore.getState().runsById[pendingRun.id];
      if (currentRun?.phase === "sending") {
        useChatRuntimeStore.getState().appendStreamingText(pendingRun.id, text);
      }
    });
    const controller = createRunStreamController(pendingRun.id, streamingTextBuffer.flush);

    try {
      for (
        let attempt = 0;
        attempt <= BUSY_RETRY_DELAYS_MS.length;
        attempt += 1
      ) {
        streamState.serverRunId = null;
        streamState.terminalEvent = null;
        streamState.completedMessages = null;
        streamState.streamError = null;

        await new Promise<void>((resolve) => {
          const stream = streamMessage(
            resumeEntry === undefined
              ? {
                  kind: "message",
                  content: pendingRun.content,
                }
              : {
                  kind: "resume",
                  entry: resumeEntry,
                },
            activeConversationId,
            {
              signal: controller.signal,
            },
          );

          stream.subscribe({
          next(event) {
            if (streamState.terminalEvent !== null) {
              return;
            }

            const store = useChatRuntimeStore.getState();
            const currentRun = store.runsById[pendingRun.id];
            if (!currentRun || currentRun.phase !== "sending") {
              return;
            }

            switch (event.type) {
              case AgUiEventType.RUN_STARTED:
                if (
                  (event as RunStartedEvent).threadId !==
                  activeConversationId
                ) {
                  store.markFailed(
                    pendingRun.id,
                    "The stream returned an unexpected conversation.",
                  );
                  return;
                }

                streamState.serverRunId = (event as RunStartedEvent).runId;
                break;

              case AgUiEventType.TEXT_MESSAGE_CONTENT:
                streamingTextBuffer.push(
                  (event as TextMessageContentEvent).delta,
                );
                break;

              case AgUiEventType.TOOL_CALL_START: {
                const toolEvent = event as ToolCallStartEvent;
                const metadata = toolEvent.metadata ?? {};
                store.upsertToolActivity(pendingRun.id, {
                  callId: toolEvent.toolCallId,
                  step: typeof metadata.step === "number" ? metadata.step : 0,
                  toolName: toolEvent.toolCallName,
                  status: "started",
                  errorCode: null,
                });
                break;
              }

              case AgUiEventType.TOOL_CALL_RESULT: {
                const toolEvent = event as ToolCallResultEvent;
                const metadata = toolEvent.metadata ?? {};
                const failed = metadata.status === "error";
                store.upsertToolActivity(pendingRun.id, {
                  callId: toolEvent.toolCallId,
                  step: typeof metadata.step === "number" ? metadata.step : 0,
                  toolName:
                    typeof metadata.toolName === "string"
                      ? metadata.toolName
                      : "tool",
                  status: failed ? "failed" : "success",
                  errorCode:
                    failed && typeof metadata.errorCode === "string"
                      ? metadata.errorCode
                      : null,
                  durationMs:
                    typeof metadata.durationMs === "number"
                      ? metadata.durationMs
                      : undefined,
                  phase: failed ? "execution" : undefined,
                });
                break;
              }

              case AgUiEventType.MESSAGES_SNAPSHOT: {
                const snapshotEvent = event as MessagesSnapshotEvent;
                if (snapshotEvent.metadata?.source !== "conversation-service") {
                  break;
                }

                const messages = snapshotEvent.messages
                  .map(toConversationMessage)
                  .filter(
                    (message): message is ConversationMessageResponse =>
                      message !== null,
                  );
                const userMessage = messages.at(-2);
                const assistantMessage = messages.at(-1);

                if (
                  userMessage?.role === "user" &&
                  assistantMessage?.role === "assistant"
                ) {
                  streamState.completedMessages = [
                    userMessage,
                    assistantMessage,
                  ] as const;
                }
                break;
              }

              case AgUiEventType.STEP_STARTED: {
                const stepEvent = event as StepStartedEvent;
                const label =
                  typeof stepEvent.metadata?.label === "string"
                    ? stepEvent.metadata.label
                    : "Working…";
                store.setActiveStepLabel(pendingRun.id, label);
                break;
              }

              case AgUiEventType.STEP_FINISHED:
                store.setActiveStepLabel(pendingRun.id, null);
                break;

              case AgUiEventType.RUN_FINISHED:
              case AgUiEventType.RUN_ERROR:
                streamState.terminalEvent = event;
                break;

              default:
                break;
            }
          },
          error(error) {
            streamState.streamError = error;
            resolve();
          },
          complete() {
            resolve();
          },
          });
        });

        if (
          !isConversationBusy(streamState.streamError) ||
          controller.signal.aborted ||
          attempt >= BUSY_RETRY_DELAYS_MS.length
        ) {
          break;
        }

        await wait(BUSY_RETRY_DELAYS_MS[attempt]);
        if (controller.signal.aborted) {
          break;
        }
      }
    } catch (error) {
      streamState.streamError = error;
    } finally {
      streamingTextBuffer.flush();
      releaseRunStreamController(pendingRun.id, controller);
    }

    const store = useChatRuntimeStore.getState();
    const currentRun = store.runsById[pendingRun.id];
    if (!currentRun || currentRun.phase !== "sending") {
      return;
    }

    const terminalEvent = streamState.terminalEvent;
    const completedMessages = streamState.completedMessages;
    const streamError = streamState.streamError;
    const serverRunId = streamState.serverRunId;

    if (terminalEvent?.type === AgUiEventType.RUN_FINISHED) {
      if (serverRunId === null) {
        store.markFailed(pendingRun.id, "The response completed before streaming started.");
        return;
      }

      const finishedEvent = terminalEvent as RunFinishedEvent;
      if (finishedEvent.outcome?.type === "interrupt") {
        store.markInterrupted(
          pendingRun.id,
          finishedEvent.outcome.interrupts,
        );
        return;
      }

      store.markSyncing(pendingRun.id);
      if (completedMessages) {
        await applyCompletedExchange(pendingRun, completedMessages);
      } else {
        await synchronizePendingRun(pendingRun);
      }
      return;
    }

    if (terminalEvent?.type === AgUiEventType.RUN_ERROR) {
      store.markFailed(
        pendingRun.id,
        (terminalEvent as RunErrorEvent).message,
      );
      return;
    }

    if (streamError !== null) {
      if (isUnauthorized(streamError)) {
        store.markFailed(pendingRun.id, "Please sign in again.");
        onAuthRequired();
        return;
      }

      if (isNotFound(streamError)) {
        store.markFailed(pendingRun.id, "This conversation is no longer available.");
        return;
      }

      if (isConversationBusy(streamError)) {
        store.markFailed(
          pendingRun.id,
          "This conversation is still busy. Please try again in a moment.",
        );
        return;
      }

      store.markFailed(
        pendingRun.id,
        getRuntimeErrorMessage(streamError, "Failed to send your message."),
      );
      return;
    }

    store.markFailed(
      pendingRun.id,
      serverRunId === null
        ? "The response ended before streaming started."
        : "The response ended before completion.",
    );
  };

  const stop = () => {
    const currentRunId = run?.id;

    if (!currentRunId) {
      return;
    }

    const currentRun = useChatRuntimeStore.getState().runsById[currentRunId];

    if (!currentRun || currentRun.phase !== "sending") {
      return;
    }

    flushRunStreamText(currentRunId);
    useChatRuntimeStore.getState().markCancelled(currentRunId);
    abortRunStream(currentRunId);
  };

  const resumeInterrupt = async (
    interruptId: string,
    status: ResumeEntry["status"],
    payload?: unknown,
  ) => {
    const currentRunId = run?.id;
    if (!currentRunId) {
      return false;
    }

    const store = useChatRuntimeStore.getState();
    const currentRun = store.runsById[currentRunId];
    if (
      !currentRun ||
      currentRun.phase !== "awaiting-input" ||
      !currentRun.conversationId ||
      !store.beginResume(currentRunId)
    ) {
      return false;
    }

    const sendingRun = useChatRuntimeStore.getState().runsById[currentRunId];
    if (!sendingRun) {
      return false;
    }

    const entry: ResumeEntry =
      status === "cancelled"
        ? {
            interruptId,
            status: "cancelled",
          }
        : {
            interruptId,
            status: "resolved",
            payload,
          };

    await deliverPendingRun(sendingRun, entry);
    return true;
  };

  const sendPendingRun = useEffectEvent(deliverPendingRun);

  const startNewChat = async (content: string) => {
    const store = useChatRuntimeStore.getState();
    const existingRun = findRunForConversation(store.runsById, null);

    if (existingRun && isActivePhase(existingRun)) {
      return false;
    }

    let runId: string;

    if (existingRun?.phase === "failed" && existingRun.content === content) {
      store.retryFailed(existingRun.id);
      runId = existingRun.id;
    } else {
      runId = store.enqueueNewChat(content);
    }

    try {
      const conversation = await createMutation.mutateAsync({
        message: content,
      });

      const bound = useChatRuntimeStore.getState().bindConversation(runId, conversation.id);

      if (!bound) {
        return false;
      }

      void queryClient.invalidateQueries({
        queryKey: conversationKeys.lists(userId ?? "anonymous"),
      });

      if (mountedRef.current) {
        navigate(`/chat/${conversation.id}`, { replace: true });
        return true;
      }

      const pendingRun = useChatRuntimeStore.getState().runsById[runId];
      if (pendingRun && useChatRuntimeStore.getState().claimForSending(runId)) {
        const sendingRun = useChatRuntimeStore.getState().runsById[runId];
        if (sendingRun) {
          await deliverPendingRun(sendingRun);
        }
      }
      return true;
    } catch (error) {
      const runStillExists = Boolean(useChatRuntimeStore.getState().runsById[runId]);

      if (!runStillExists) {
        return false;
      }

      if (isUnauthorized(error)) {
        useChatRuntimeStore.getState().markFailed(runId, "Please sign in again.");
        onAuthRequired();
        return false;
      }

      if (isNotFound(error)) {
        useChatRuntimeStore
          .getState()
          .markFailed(runId, "This conversation is no longer available.");
        return false;
      }

      useChatRuntimeStore
        .getState()
        .markFailed(runId, getRuntimeErrorMessage(error, "Failed to start a new chat."));
      return false;
    }
  };

  const submitMessage = async (content: string) => {
    if (!conversationId) {
      return startNewChat(content);
    }

    const store = useChatRuntimeStore.getState();
    const existingRun = findRunForConversation(store.runsById, conversationId);

    if (existingRun && isActivePhase(existingRun)) {
      return false;
    }

    if (existingRun?.phase === "failed" && existingRun.content === content) {
      store.retryFailed(existingRun.id);
      return true;
    }

    store.enqueueConversationMessage(conversationId, content);
    return true;
  };

  useEffect(() => {
    mountedRef.current = true;

    return () => {
      mountedRef.current = false;
    };
  }, []);

  const handleHistoryFailure = useEffectEvent((error: unknown) => {
    if (isUnauthorized(error)) {
      onAuthRequired();
    }
  });

  useEffect(() => {
    if (messagesQuery.error) {
      handleHistoryFailure(messagesQuery.error);
    }
  }, [messagesQuery.error]);

  useEffect(() => {
    if (!conversationId) {
      return;
    }

    const store = useChatRuntimeStore.getState();
    const pendingRun = Object.values(store.runsById).find(
      (item) => item.conversationId === conversationId && item.phase === "awaiting-send",
    );

    if (!pendingRun || !store.claimForSending(pendingRun.id)) {
      return;
    }

    void sendPendingRun(pendingRun);
  }, [conversationId, run?.id, run?.phase]);

  return {
    run,
    messages: flattenMessageHistory(messagesQuery.data),
    historyState: (!userId || !conversationId
      ? { status: "idle" }
      : messagesQuery.isPending
        ? { status: "loading" }
        : messagesQuery.isError && (messagesQuery.data?.pages.length ?? 0) === 0
          ? { status: "error", error: messagesQuery.error }
          : { status: "ready" }) satisfies HistoryState,
    retryHistory: messagesQuery.refetch,
    hasOlderMessages: messagesQuery.hasNextPage,
    isLoadingOlderMessages: messagesQuery.isFetchingNextPage,
    olderMessagesError: messagesQuery.isFetchNextPageError,
    loadOlderMessages: messagesQuery.fetchNextPage,
    isBusy: Boolean(run && isActivePhase(run)),
    syncFailed: run?.phase === "sync-failed",
    isSending:
      run?.phase === "creating-conversation" ||
      run?.phase === "awaiting-send" ||
      run?.phase === "sending" ||
      run?.phase === "syncing-history",
    error: run?.phase === "failed" || run?.phase === "sync-failed" ? run.error : null,
    isAwaitingInput: run?.phase === "awaiting-input",
    interrupts: run?.interrupts ?? [],
    submitMessage,
    resumeInterrupt,
    stop,
    streamingText: run?.streamingText ?? "",
    retrySync: () => {
      if (run?.phase === "sync-failed" && useChatRuntimeStore.getState().beginSyncRetry(run.id)) {
        void synchronizePendingRun(run);
      }
    },
  };
};
