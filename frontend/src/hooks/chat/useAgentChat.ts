import { useEffect, useEffectEvent, useMemo, useRef } from "react";
import type { BaseEvent, ResumeEntry, RunFinishedEvent, RunErrorEvent } from "@ag-ui/core";
import { useQueryClient } from "@tanstack/react-query";

import { conversationKeys } from "@/data-provider/Conversations";
import { ApiError } from "@/shared/api/client";
import { cancelConversationRun, streamMessage } from "@/data-provider/Conversations/requests";
import {
  applyAgUiEvent,
  appendStreamingText,
  beginResume,
  beginSyncRetry,
  bindConversation,
  cancelRun as cancelRunCommand,
  claimForSending,
  enqueueRun,
  markFailed,
  markSyncing,
  removeRun,
  requestCancel,
  retryFailed,
} from "@/store/chat";
import { findRunForConversation, toAgentRunStatus } from "@/store/chat";
import type { AgentRunStatus, ChatRun } from "@/store/chat";
import { useChatRuntimeStore } from "@/store/chat";
import {
  abortRunStream,
  attachRunStreamFlusher,
  createRunAbortController,
  flushRunStreamText,
  getRunAbortController,
  releaseRunAbortController,
} from "./runAbortControllers";
import { applyCompletedExchange, synchronizePendingRun } from "./runHistorySync";
import { createStreamingTextBuffer } from "./streamingTextBuffer";

const AgUiEventType = {
  RUN_FINISHED: "RUN_FINISHED",
  RUN_ERROR: "RUN_ERROR",
} as const;

const BUSY_RETRY_DELAYS_MS = [150, 300, 600] as const;

const wait = (milliseconds: number) =>
  new Promise<void>((resolve) => {
    window.setTimeout(resolve, milliseconds);
  });

const isUnauthorized = (error: unknown) => error instanceof ApiError && error.status === 401;

const isNotFound = (error: unknown) => error instanceof ApiError && error.status === 404;

const isConversationBusy = (error: unknown) => {
  if (typeof error === "object" && error !== null && "status" in error && error.status === 409) {
    return true;
  }

  return error instanceof Error && error.message.includes("Conversation is busy");
};

const getRuntimeErrorMessage = (error: unknown, fallback: string) =>
  error instanceof Error ? error.message : fallback;

const isAbortError = (error: unknown) =>
  error instanceof DOMException && error.name === "AbortError";

export interface UseAgentChatOptions {
  userId: string | null;
  conversationId: string | null;
  launcher: {
    createConversation: (input: {
      content: string;
      signal?: AbortSignal;
    }) => Promise<{ id: string }>;
    navigateToConversation: (conversationId: string) => void;
  };
  onAuthRequired: () => void;
}

export interface UseAgentChatResult {
  activeRunId: string | null;
  activeAbortController: AbortController | null;
  runStatus: AgentRunStatus;
  isBusy: boolean;
  isSending: boolean;
  isAwaitingInput: boolean;
  syncFailed: boolean;
  submitMessage: (content: string) => Promise<boolean>;
  resumeInterrupt: (entry: ResumeEntry) => Promise<boolean>;
  retrySync: () => void;
  cancelRun: () => Promise<boolean>;
}

export const useAgentChat = ({
  userId,
  conversationId,
  launcher,
  onAuthRequired,
}: UseAgentChatOptions): UseAgentChatResult => {
  const queryClient = useQueryClient();
  const mountedRef = useRef(false);

  const run = useChatRuntimeStore((state) =>
    userId ? findRunForConversation(state.runsById, conversationId) : undefined,
  );
  const runStatus = useMemo(() => toAgentRunStatus(run), [run]);
  const activeRunId = runStatus.kind === "idle" ? null : runStatus.runId;
  const activeAbortController = getRunAbortController(activeRunId);

  const dispatch = useChatRuntimeStore.getState().dispatch;
  const { createConversation, navigateToConversation } = launcher;

  const isBusy =
    run !== undefined &&
    (run.phase === "creating-conversation" ||
      run.phase === "awaiting-send" ||
      run.phase === "sending" ||
      run.phase === "cancelling" ||
      run.phase === "awaiting-input" ||
      run.phase === "syncing-history" ||
      run.phase === "sync-failed");
  const isSending =
    run?.phase === "creating-conversation" ||
    run?.phase === "awaiting-send" ||
    run?.phase === "sending" ||
    run?.phase === "cancelling" ||
    run?.phase === "syncing-history";

  const releaseFailedRun = (runId: string) => {
    releaseRunAbortController(runId);
  };

  const syncFinishedRun = async (pendingRun: ChatRun) => {
    if (pendingRun.completedExchange) {
      await applyCompletedExchange(pendingRun, pendingRun.completedExchange, {
        queryClient,
        userId,
        onAuthRequired,
      });
      return;
    }

    await synchronizePendingRun(pendingRun, {
      queryClient,
      userId,
      onAuthRequired,
    });
  };

  const syncCancelledRun = async (pendingRun: ChatRun) => {
    if (!pendingRun.conversationId) {
      return;
    }

    const queryKey = conversationKeys.messages(userId ?? "anonymous", pendingRun.conversationId);
    try {
      await queryClient.invalidateQueries({ queryKey }, { throwOnError: true });
      dispatch(removeRun(pendingRun.id));
      releaseRunAbortController(pendingRun.id);
    } catch (error) {
      if (isUnauthorized(error)) {
        onAuthRequired();
      }
    }
  };

  const deliverPendingRun = async (pendingRun: ChatRun, resumeEntry?: ResumeEntry) => {
    if (pendingRun.phase !== "sending" || !pendingRun.conversationId) {
      return;
    }

    const activeConversationId = pendingRun.conversationId;
    const controller =
      getRunAbortController(pendingRun.id) ?? createRunAbortController(pendingRun.id);
    if (controller.signal.aborted) {
      return;
    }

    await queryClient.cancelQueries({
      queryKey: conversationKeys.messages(userId ?? "anonymous", activeConversationId),
    });

    const streamState: {
      terminalEvent: BaseEvent | null;
      streamError: unknown;
    } = {
      terminalEvent: null,
      streamError: null,
    };
    const streamingTextBuffer = createStreamingTextBuffer((text) => {
      const currentRun = useChatRuntimeStore.getState().runsById[pendingRun.id];
      if (currentRun?.phase === "sending") {
        dispatch(appendStreamingText({ runId: pendingRun.id, delta: text }));
      }
    });
    attachRunStreamFlusher(pendingRun.id, streamingTextBuffer.flush);

    try {
      for (let attempt = 0; attempt <= BUSY_RETRY_DELAYS_MS.length; attempt += 1) {
        streamState.terminalEvent = null;
        streamState.streamError = null;

        await new Promise<void>((resolve) => {
          const stream = streamMessage(
            resumeEntry === undefined
              ? { kind: "message", content: pendingRun.content }
              : { kind: "resume", entry: resumeEntry },
            activeConversationId,
            { signal: controller.signal },
          );

          stream.subscribe({
            next(event) {
              if (streamState.terminalEvent !== null) {
                return;
              }

              const currentRun = useChatRuntimeStore.getState().runsById[pendingRun.id];
              if (currentRun?.phase !== "sending" && currentRun?.phase !== "cancelling") {
                return;
              }

              if (
                event.type === AgUiEventType.RUN_FINISHED ||
                event.type === AgUiEventType.RUN_ERROR
              ) {
                streamState.terminalEvent = event;
                streamingTextBuffer.flush();
              }

              dispatch(
                applyAgUiEvent({
                  runId: pendingRun.id,
                  event,
                  conversationId: activeConversationId,
                }),
              );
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
      if (!isAbortError(error)) {
        streamState.streamError = error;
      }
    } finally {
      streamingTextBuffer.flush();
      releaseRunAbortController(pendingRun.id, controller);
    }

    const currentRun = useChatRuntimeStore.getState().runsById[pendingRun.id];
    if (!currentRun || currentRun.phase !== "sending") {
      if (currentRun?.phase === "syncing-history") {
        await syncFinishedRun(currentRun);
      } else if (currentRun?.phase === "cancelled") {
        await syncCancelledRun(currentRun);
      }
      return;
    }

    const terminalEvent = streamState.terminalEvent;
    const streamError = streamState.streamError;

    if (terminalEvent?.type === AgUiEventType.RUN_FINISHED) {
      if (currentRun.serverRunId === null) {
        dispatch(
          markFailed({
            runId: pendingRun.id,
            error: "The response completed before streaming started.",
          }),
        );
        releaseFailedRun(pendingRun.id);
        return;
      }

      const finishedEvent = terminalEvent as RunFinishedEvent;
      if (finishedEvent.outcome?.type === "interrupt") {
        releaseRunAbortController(pendingRun.id);
        return;
      }

      const syncing = dispatch(markSyncing(pendingRun.id));
      if (syncing.status === "accepted" && syncing.run) {
        await syncFinishedRun(syncing.run);
      }
      return;
    }

    if (terminalEvent?.type === AgUiEventType.RUN_ERROR) {
      dispatch(
        markFailed({
          runId: pendingRun.id,
          error: (terminalEvent as RunErrorEvent).message,
        }),
      );
      releaseFailedRun(pendingRun.id);
      return;
    }

    if (streamError !== null) {
      const errorMessages = {
        unauthorized: "Please sign in again.",
        notFound: "This conversation is no longer available.",
        busy: "This conversation is still busy. Please try again in a moment.",
      };

      if (isUnauthorized(streamError)) {
        dispatch(markFailed({ runId: pendingRun.id, error: errorMessages.unauthorized }));
        releaseFailedRun(pendingRun.id);
        onAuthRequired();
        return;
      }

      if (isNotFound(streamError)) {
        dispatch(markFailed({ runId: pendingRun.id, error: errorMessages.notFound }));
        releaseFailedRun(pendingRun.id);
        return;
      }

      if (isConversationBusy(streamError)) {
        dispatch(markFailed({ runId: pendingRun.id, error: errorMessages.busy }));
        releaseFailedRun(pendingRun.id);
        return;
      }

      dispatch(
        markFailed({
          runId: pendingRun.id,
          error: getRuntimeErrorMessage(streamError, "Failed to send your message."),
        }),
      );
      releaseFailedRun(pendingRun.id);
      return;
    }

    dispatch(
      markFailed({
        runId: pendingRun.id,
        error:
          currentRun.serverRunId === null
            ? "The response ended before streaming started."
            : "The response ended before completion.",
      }),
    );
    releaseFailedRun(pendingRun.id);
  };

  const sendPendingRun = useEffectEvent(deliverPendingRun);

  const startNewChat = async (content: string) => {
    const store = useChatRuntimeStore.getState();
    const existingRun = findRunForConversation(store.runsById, null);

    if (existingRun && existingRun.phase !== "failed" && existingRun.phase !== "cancelled") {
      return false;
    }

    let runId: string;
    let controller;

    if (existingRun?.phase === "failed" && existingRun.content === content) {
      const retried = dispatch(retryFailed(existingRun.id));
      if (retried.status !== "accepted" || !retried.run) {
        return false;
      }
      runId = existingRun.id;
      controller = createRunAbortController(runId);
    } else {
      runId = crypto.randomUUID();
      controller = createRunAbortController(runId);
      const enqueued = dispatch(
        enqueueRun({
          runId,
          conversationId: null,
          content,
        }),
      );
      if (enqueued.status !== "accepted") {
        releaseRunAbortController(runId);
        return false;
      }
    }

    try {
      const conversation = await createConversation({
        content,
        signal: controller.signal,
      });
      const bound = dispatch(
        bindConversation({
          runId,
          conversationId: conversation.id,
        }),
      );

      if (bound.status !== "accepted") {
        releaseRunAbortController(runId);
        return false;
      }

      if (mountedRef.current) {
        navigateToConversation(conversation.id);
        return true;
      }

      const pendingRun = useChatRuntimeStore.getState().runsById[runId];
      const claimed = pendingRun
        ? dispatch(claimForSending(runId))
        : { status: "rejected" as const };
      if (claimed.status === "accepted" && claimed.run) {
        await deliverPendingRun(claimed.run);
      }
      return true;
    } catch (error) {
      const runStillExists = Boolean(useChatRuntimeStore.getState().runsById[runId]);
      const currentRun = useChatRuntimeStore.getState().runsById[runId];

      if (!runStillExists || controller.signal.aborted || currentRun?.phase === "cancelled") {
        releaseRunAbortController(runId);
        return false;
      }

      if (isUnauthorized(error)) {
        dispatch(markFailed({ runId, error: "Please sign in again." }));
        releaseRunAbortController(runId);
        onAuthRequired();
        return false;
      }

      if (isNotFound(error)) {
        dispatch(
          markFailed({
            runId,
            error: "This conversation is no longer available.",
          }),
        );
        releaseRunAbortController(runId);
        return false;
      }

      dispatch(
        markFailed({
          runId,
          error: getRuntimeErrorMessage(error, "Failed to start a new chat."),
        }),
      );
      releaseRunAbortController(runId);
      return false;
    }
  };

  const submitMessage = async (content: string) => {
    if (!conversationId) {
      return startNewChat(content);
    }

    const store = useChatRuntimeStore.getState();
    const existingRun = findRunForConversation(store.runsById, conversationId);

    if (existingRun && existingRun.phase !== "failed" && existingRun.phase !== "cancelled") {
      return false;
    }

    if (existingRun?.phase === "failed" && existingRun.content === content) {
      const retried = dispatch(retryFailed(existingRun.id));
      if (retried.status !== "accepted") {
        return false;
      }
      createRunAbortController(existingRun.id);
      return true;
    }

    const runId = crypto.randomUUID();
    createRunAbortController(runId);
    const enqueued = dispatch(
      enqueueRun({
        runId,
        conversationId,
        content,
      }),
    );
    if (enqueued.status !== "accepted") {
      releaseRunAbortController(runId);
      return false;
    }

    return true;
  };

  const resumeInterrupt = async (entry: ResumeEntry): Promise<boolean> => {
    if (runStatus.kind !== "awaiting-input") {
      return false;
    }

    const resumed = dispatch(beginResume(runStatus.runId));
    if (resumed.status !== "accepted" || !resumed.run) {
      return false;
    }

    await deliverPendingRun(resumed.run, entry);
    return true;
  };

  const retrySync = () => {
    if (runStatus.kind !== "sync-failed") {
      return;
    }

    const retried = dispatch(beginSyncRetry(runStatus.runId));
    if (retried.status === "accepted" && retried.run) {
      void syncFinishedRun(retried.run);
    }
  };

  const cancelRun = async () => {
    if (
      runStatus.kind === "idle" ||
      runStatus.kind === "failed" ||
      runStatus.kind === "cancelled" ||
      runStatus.kind === "cancelling"
    ) {
      return false;
    }

    const runId = runStatus.runId;
    flushRunStreamText(runId);

    if (runStatus.kind === "sending") {
      if (!runStatus.agentRunId) {
        return false;
      }

      const requested = dispatch(requestCancel(runId));
      if (requested.status !== "accepted" || !requested.run) {
        return false;
      }

      if (requested.run.conversationId) {
        try {
          await cancelConversationRun(requested.run.conversationId, runStatus.agentRunId);
          return true;
        } catch (error) {
          if (error instanceof ApiError && error.status === 409) {
            return true;
          }
          if (isUnauthorized(error)) {
            onAuthRequired();
          }
        }
      }

      abortRunStream(runId);
      const cancelled = dispatch(cancelRunCommand(runId));
      if (cancelled.status === "accepted") {
        releaseRunAbortController(runId);
      }
      return cancelled.status === "accepted";
    }

    abortRunStream(runId);

    if (runStatus.kind === "syncing-history" || runStatus.kind === "sync-failed") {
      const queryKey = conversationKeys.messages(userId ?? "anonymous", conversationId ?? "new");
      void queryClient.cancelQueries({ queryKey });
    }

    const cancelled = dispatch(cancelRunCommand(runId));
    if (cancelled.status === "accepted") {
      releaseRunAbortController(runId);
      if (runStatus.kind === "syncing-history" || runStatus.kind === "sync-failed") {
        void queryClient.invalidateQueries({
          queryKey: conversationKeys.messages(userId ?? "anonymous", conversationId ?? "new"),
        });
      }
    }

    return cancelled.status === "accepted";
  };

  useEffect(() => {
    mountedRef.current = true;

    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    if (!conversationId) {
      return;
    }

    const store = useChatRuntimeStore.getState();
    const pendingRun = Object.values(store.runsById).find(
      (item) => item.conversationId === conversationId && item.phase === "awaiting-send",
    );
    if (!pendingRun) {
      return;
    }

    createRunAbortController(pendingRun.id);
    const claimed = dispatch(claimForSending(pendingRun.id));
    if (claimed.status === "accepted" && claimed.run) {
      void sendPendingRun(claimed.run);
    }
  }, [conversationId, dispatch, run?.id, run?.phase]);

  return {
    activeRunId,
    activeAbortController,
    runStatus,
    isBusy,
    isSending,
    isAwaitingInput: runStatus.kind === "awaiting-input",
    syncFailed: runStatus.kind === "sync-failed",
    submitMessage,
    resumeInterrupt,
    retrySync,
    cancelRun,
  };
};
