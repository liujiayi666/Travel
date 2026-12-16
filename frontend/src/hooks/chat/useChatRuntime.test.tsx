import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { EventType } from "@ag-ui/core";
import { act, renderHook, waitFor } from "@testing-library/react";
import {
  concat,
  defer,
  from,
  mergeMap,
  Subject,
  throwError,
  type Observable,
} from "rxjs";
import {
  StrictMode,
  useLayoutEffect,
  type ReactNode,
} from "react";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import {
  conversationKeys,
  type MessageHistoryCache,
  type MessageStreamEvent,
} from "@/data-provider/Conversations";
import { ApiError } from "@/shared/api/client";
import { useChatRuntimeStore } from "@/store/chat";
import { useChatRuntime } from "./useChatRuntime";

const {
  createConversationMock,
  getConversationMessageListMock,
  streamMessageMock,
} = vi.hoisted(() => ({
  createConversationMock: vi.fn(),
  getConversationMessageListMock: vi.fn(),
  streamMessageMock: vi.fn(),
}));

vi.mock("@/data-provider/Conversations/requests", () => ({
  createConversation: createConversationMock,
  getConversationList: vi.fn().mockResolvedValue([]),
  getConversationMessageList: getConversationMessageListMock,
  streamMessage: streamMessageMock,
}));

const conversationId = "19b20fdc-511c-4f9c-8d7e-3b8d7d85f8c0";
const createdConversation = {
  id: conversationId,
  title: "杭州玩两天",
  createdAt: "2026-11-09T00:00:00Z",
  updatedAt: "2026-11-09T00:00:00Z",
};

const userMessage = {
  id: "message-user",
  conversationId,
  role: "user" as const,
  content: "杭州玩两天",
  createdAt: "2026-11-09T00:00:00Z",
};

const assistantMessage = {
  id: "message-assistant",
  conversationId,
  role: "assistant" as const,
  content: "先去西湖。",
  createdAt: "2026-11-09T00:00:01Z",
};

function eventStream(
  events: MessageStreamEvent[],
  error?: unknown,
): Observable<MessageStreamEvent> {
  const source = from(events);

  return error === undefined
    ? source
    : concat(source, throwError(() => error));
}

const runStartedEvent = {
  type: EventType.RUN_STARTED,
  threadId: conversationId,
  runId: "server-run-1",
} satisfies MessageStreamEvent;

const textDeltaEvent = (delta: string) =>
  ({
    type: EventType.TEXT_MESSAGE_CONTENT,
    messageId: "assistant-stream-message",
    delta,
  }) satisfies MessageStreamEvent;

const canonicalSnapshotEvent = {
  type: EventType.MESSAGES_SNAPSHOT,
  metadata: {
    source: "conversation-service",
  },
  messages: [
    {
      id: userMessage.id,
      role: "user",
      content: userMessage.content,
      metadata: {
        conversationId,
        createdAt: userMessage.createdAt,
      },
    },
    {
      id: assistantMessage.id,
      role: "assistant",
      content: assistantMessage.content,
      metadata: {
        conversationId,
        createdAt: assistantMessage.createdAt,
      },
    },
  ],
} satisfies MessageStreamEvent;

const runFinishedEvent = {
  type: EventType.RUN_FINISHED,
  threadId: conversationId,
  runId: "server-run-1",
} satisfies MessageStreamEvent;

const plannerStepStartedEvent = {
  type: EventType.STEP_STARTED,
  stepName: "travel_planning",
  metadata: {
    label: "Planning your itinerary…",
  },
} satisfies MessageStreamEvent;

const plannerStepFinishedEvent = {
  type: EventType.STEP_FINISHED,
  stepName: "travel_planning",
} satisfies MessageStreamEvent;

const budgetInterruptEvent = {
  type: EventType.RUN_FINISHED,
  threadId: conversationId,
  runId: "server-run-1",
  outcome: {
    type: "interrupt",
    interrupts: [
      {
        id: "budget-interrupt-1",
        reason: "budget_conflict",
        message: "当前方案超出预算。",
        metadata: {
          budget: "5000",
          currency: "CNY",
          estimated_total: "6200",
          over_by: "1200",
        },
      },
    ],
  },
} satisfies MessageStreamEvent;

function successfulStream(): Observable<MessageStreamEvent> {
  return eventStream([
    runStartedEvent,
    textDeltaEvent("先去西湖。"),
    canonicalSnapshotEvent,
    runFinishedEvent,
  ]);
}

function failedEventStream(): Observable<MessageStreamEvent> {
  return eventStream([
    runStartedEvent,
    textDeltaEvent("先去"),
    {
      type: EventType.RUN_ERROR,
      code: "provider_error",
      message: "generation failed",
    } satisfies MessageStreamEvent,
  ]);
}

function preRunFailedStream(): Observable<MessageStreamEvent> {
  return eventStream([
    {
      type: EventType.RUN_ERROR,
      code: "internal_error",
      message: "The response could not be completed.",
    } satisfies MessageStreamEvent,
  ]);
}

function failingStream(
  error: unknown,
): Observable<MessageStreamEvent> {
  return eventStream([], error);
}

function gatedSuccessfulStream(
  gate: Promise<void>,
): Observable<MessageStreamEvent> {
  return defer(() => from(gate).pipe(mergeMap(() => successfulStream())));
}

function gatedFailingStream(
  gate: Promise<void>,
  error: unknown,
): Observable<MessageStreamEvent> {
  return defer(() =>
    from(gate).pipe(mergeMap(() => eventStream([], error))),
  );
}

const createWrapper = () => {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: { retry: false },
    },
  });
  let latestPath = "";

  const LocationProbe = () => {
    const location = useLocation();

    useLayoutEffect(() => {
      latestPath = location.pathname;
    }, [location.pathname]);

    return null;
  };

  const Wrapper = ({ children }: { children: ReactNode }) => (
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <MemoryRouter>
          <LocationProbe />
          {children}
        </MemoryRouter>
      </QueryClientProvider>
    </StrictMode>
  );

  return {
    getPath: () => latestPath,
    queryClient,
    Wrapper,
  };
};

describe("useChatRuntime", () => {
  beforeEach(() => {
    useChatRuntimeStore.getState().clearAll();
    createConversationMock.mockReset();
    getConversationMessageListMock.mockReset();
    streamMessageMock.mockReset();
    getConversationMessageListMock.mockResolvedValue({
      items: [],
      hasMore: false,
      nextCursor: null,
    });
  });

  it("navigates after creating and sends once for the bound conversation", async () => {
    createConversationMock.mockResolvedValue(createdConversation);
    streamMessageMock.mockImplementation(successfulStream);

    const { getPath, queryClient, Wrapper } = createWrapper();
    const onAuthRequired = vi.fn();
    const { result, rerender } = renderHook(
      ({ conversationId: currentConversationId }) =>
        useChatRuntime(
          "user-1",
          currentConversationId,
          onAuthRequired,
        ),
      {
        wrapper: Wrapper,
        initialProps: { conversationId: null as string | null },
      },
    );

    await act(async () => {
      await result.current.submitMessage("杭州玩两天");
    });

    expect(createConversationMock).toHaveBeenCalledWith({
      message: "杭州玩两天",
    });
    expect(getPath()).toBe(`/chat/${conversationId}`);
    expect(
      Object.values(useChatRuntimeStore.getState().runsById),
    ).toEqual([
      expect.objectContaining({
        conversationId,
        phase: "awaiting-send",
      }),
    ]);

    rerender({ conversationId });

    await waitFor(() => {
      expect(streamMessageMock).toHaveBeenCalledTimes(1);
      expect(useChatRuntimeStore.getState().runsById).toEqual({});
    });
    expect(getConversationMessageListMock).toHaveBeenCalledTimes(1);

    const history = queryClient.getQueryData<MessageHistoryCache>(
      conversationKeys.messages("user-1", conversationId),
    );
    expect(history?.pages.flatMap((page) => page.items)).toEqual([
      userMessage,
      assistantMessage,
    ]);
  });

  it("keeps completed messages when an in-flight history request resolves late", async () => {
    let resolveHistory!: (page: MessageHistoryCache["pages"][number]) => void;
    const historyGate = new Promise<MessageHistoryCache["pages"][number]>(
      (resolve) => {
        resolveHistory = resolve;
      },
    );
    getConversationMessageListMock.mockReturnValueOnce(historyGate);
    streamMessageMock.mockImplementation(successfulStream);
    useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { queryClient, Wrapper } = createWrapper();

    renderHook(
      () => useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById).toEqual({});
    });

    resolveHistory({
      items: [
        {
          id: "stale-message",
          conversationId,
          role: "assistant",
          content: "Stale history",
          createdAt: "2026-11-08T00:00:00Z",
        },
      ],
      hasMore: false,
      nextCursor: null,
    });
    await act(async () => {
      await Promise.resolve();
    });

    const history = queryClient.getQueryData<MessageHistoryCache>(
      conversationKeys.messages("user-1", conversationId),
    );
    expect(history?.pages.flatMap((page) => page.items)).toEqual([
      userMessage,
      assistantMessage,
    ]);
    expect(getConversationMessageListMock).toHaveBeenCalledTimes(1);
  });

  it("exposes planner progress before assistant text arrives", async () => {
    const stream = new Subject<MessageStreamEvent>();
    streamMessageMock.mockReturnValue(stream.asObservable());
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "北京到云南");
    const { Wrapper } = createWrapper();

    renderHook(
      () => useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );
    await waitFor(() => {
      expect(streamMessageMock).toHaveBeenCalledOnce();
    });

    act(() => {
      stream.next(runStartedEvent);
      stream.next(plannerStepStartedEvent);
    });
    await waitFor(() => {
      expect(
        useChatRuntimeStore.getState().runsById[runId].activeStepLabel,
      ).toBe("Planning your itinerary…");
    });

    act(() => {
      stream.next(plannerStepFinishedEvent);
      stream.next(textDeltaEvent("先去西湖。"));
      stream.next(canonicalSnapshotEvent);
      stream.next(runFinishedEvent);
      stream.complete();
    });
    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById).toEqual({});
    });
  });

  it("keeps the run visible when a completed response is absent from history", async () => {
    streamMessageMock.mockReturnValue(
      eventStream([runStartedEvent, runFinishedEvent]),
    );
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "北京到云南");
    const { Wrapper } = createWrapper();

    renderHook(
      () => useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
        phase: "sync-failed",
        content: "北京到云南",
        error: "The response finished, but its messages were not saved.",
      });
    });
  });

  it("keeps the conversation and retries the same run after a send failure", async () => {
    createConversationMock.mockResolvedValue(createdConversation);
    streamMessageMock
      .mockImplementationOnce(() =>
        failingStream(new Error("temporary failure")),
      )
      .mockImplementationOnce(successfulStream);

    const { Wrapper } = createWrapper();
    const onAuthRequired = vi.fn();
    const { result, rerender } = renderHook(
      ({ conversationId: currentConversationId }) =>
        useChatRuntime(
          "user-1",
          currentConversationId,
          onAuthRequired,
        ),
      {
        wrapper: Wrapper,
        initialProps: { conversationId: null as string | null },
      },
    );

    await act(async () => {
      await result.current.submitMessage("杭州玩两天");
    });

    rerender({ conversationId });

    await waitFor(() => {
      expect(streamMessageMock).toHaveBeenCalledTimes(1);
      expect(
        Object.values(useChatRuntimeStore.getState().runsById)[0],
      ).toMatchObject({
        conversationId,
        phase: "failed",
        content: "杭州玩两天",
      });
    });

    await act(async () => {
      await result.current.submitMessage("杭州玩两天");
    });

    await waitFor(() => {
      expect(streamMessageMock).toHaveBeenCalledTimes(2);
      expect(createConversationMock).toHaveBeenCalledTimes(1);
      expect(useChatRuntimeStore.getState().runsById).toEqual({});
    });
  });

  it("opens authentication when conversation creation returns 401", async () => {
    createConversationMock.mockRejectedValue(
      new ApiError(401, "Unauthorized"),
    );

    const { getPath, Wrapper } = createWrapper();
    const onAuthRequired = vi.fn();
    const { result } = renderHook(
      () =>
        useChatRuntime("user-1", null, onAuthRequired),
      { wrapper: Wrapper },
    );

    await act(async () => {
      await result.current.submitMessage("杭州玩两天");
    });

    expect(onAuthRequired).toHaveBeenCalledOnce();
    expect(getPath()).toBe("/");
    expect(streamMessageMock).not.toHaveBeenCalled();
    expect(
      Object.values(useChatRuntimeStore.getState().runsById)[0],
    ).toMatchObject({
      phase: "failed",
      error: "Please sign in again.",
    });
  });

  it("finishes the initial send when the runtime unmounts during creation", async () => {
    let resolveCreate!: (conversation: typeof createdConversation) => void;
    createConversationMock.mockReturnValue(
      new Promise<typeof createdConversation>((resolve) => {
        resolveCreate = resolve;
      }),
    );
    streamMessageMock.mockImplementation(successfulStream);

    const { getPath, Wrapper } = createWrapper();
    const { result, unmount } = renderHook(
      () => useChatRuntime("user-1", null, vi.fn()),
      { wrapper: Wrapper },
    );

    let submitPromise!: Promise<boolean>;
    act(() => {
      submitPromise = result.current.submitMessage("杭州玩两天");
    });

    unmount();
    resolveCreate(createdConversation);

    await act(async () => {
      await submitPromise;
    });

    expect(getPath()).toBe("/");
    expect(streamMessageMock).toHaveBeenCalledOnce();
    expect(useChatRuntimeStore.getState().runsById).toEqual({});
  });

  it("ignores a creation error after the session reset", async () => {
    let rejectCreate!: (error: unknown) => void;
    createConversationMock.mockReturnValue(
      new Promise((_, reject) => {
        rejectCreate = reject;
      }),
    );

    const { Wrapper } = createWrapper();
    const onAuthRequired = vi.fn();
    const { result, unmount } = renderHook(
      () => useChatRuntime("user-1", null, onAuthRequired),
      { wrapper: Wrapper },
    );

    let submitPromise!: Promise<boolean>;
    act(() => {
      submitPromise = result.current.submitMessage("杭州玩两天");
    });

    useChatRuntimeStore.getState().clearAll();
    unmount();
    rejectCreate(new ApiError(401, "Unauthorized"));

    await act(async () => {
      await submitPromise;
    });

    expect(onAuthRequired).not.toHaveBeenCalled();
    expect(useChatRuntimeStore.getState().runsById).toEqual({});
  });

  it("retries history synchronization without resending the message", async () => {
    streamMessageMock.mockImplementation(successfulStream);
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { queryClient, Wrapper } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    vi.spyOn(queryClient, "setQueryData").mockImplementationOnce(() => {
      throw new Error("cache unavailable");
    });

    const { result } = renderHook(
      () =>
        useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
        phase: "sync-failed",
        error: "cache unavailable",
      });
    });
    expect(streamMessageMock).toHaveBeenCalledTimes(1);

    getConversationMessageListMock.mockResolvedValue({
      items: [userMessage, assistantMessage],
      hasMore: false,
      nextCursor: null,
    });
    act(() => {
      result.current.retrySync();
    });

    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById).toEqual({});
      expect(streamMessageMock).toHaveBeenCalledTimes(1);
    });
    expect(invalidateSpy).toHaveBeenCalledWith(
      {
        queryKey: conversationKeys.messages("user-1", conversationId),
      },
      { throwOnError: true },
    );
  });

  it("keeps partial text and skips history sync on RUN_ERROR", async () => {
    streamMessageMock.mockImplementation(failedEventStream);
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { queryClient, Wrapper } = createWrapper();
    const invalidateSpy = vi.spyOn(
      queryClient,
      "invalidateQueries",
    );

    renderHook(
      () =>
        useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
        phase: "failed",
        streamingText: "先去",
        error: "generation failed",
      });
    });
    expect(invalidateSpy).not.toHaveBeenCalled();
  });

  it("handles failures before the server assigns a run id", async () => {
    streamMessageMock.mockImplementation(preRunFailedStream);
    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { Wrapper } = createWrapper();

    renderHook(
      () =>
        useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
        phase: "failed",
        error: "The response could not be completed.",
      });
    });
  });

  it("stops an active stream without syncing history or applying late events", async () => {
    const streamEvents = new Subject<MessageStreamEvent>();
    let capturedSignal: AbortSignal | undefined;

    streamMessageMock.mockImplementation(
      (
        _payload: unknown,
        _conversationId: string,
        options: { signal?: AbortSignal },
      ) => {
        capturedSignal = options.signal;
        return streamEvents.asObservable();
      },
    );

    const runId = useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { queryClient, Wrapper } = createWrapper();
    const invalidateSpy = vi.spyOn(queryClient, "invalidateQueries");
    const { result } = renderHook(
      () => useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );

    await waitFor(() => expect(capturedSignal).toBeDefined());

    act(() => {
      streamEvents.next(runStartedEvent);
      streamEvents.next(textDeltaEvent("先去"));
    });

    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
        phase: "sending",
        streamingText: "先去",
      });
    });

    act(() => {
      result.current.stop();
    });

    expect(capturedSignal?.aborted).toBe(true);
    expect(useChatRuntimeStore.getState().runsById[runId]).toMatchObject({
      phase: "cancelled",
      streamingText: "先去",
    });

    act(() => {
      streamEvents.next(canonicalSnapshotEvent);
      streamEvents.next(runFinishedEvent);
      streamEvents.complete();
    });

    expect(useChatRuntimeStore.getState().runsById[runId]?.phase).toBe(
      "cancelled",
    );
    expect(invalidateSpy).not.toHaveBeenCalled();
  });

  it("keeps an active stream running when the user switches conversation", async () => {
    let releaseStream!: () => void;
    const streamGate = new Promise<void>((resolve) => {
      releaseStream = resolve;
    });
    let capturedSignal: AbortSignal | undefined;

    streamMessageMock.mockImplementation(
      (
        _payload: unknown,
        _conversationId: string,
        options: { signal?: AbortSignal },
      ) => {
        capturedSignal = options.signal;
        return gatedSuccessfulStream(streamGate);
      },
    );

    useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { queryClient, Wrapper } = createWrapper();
    const { rerender } = renderHook(
      ({ currentConversationId }) =>
        useChatRuntime("user-1", currentConversationId, vi.fn()),
      {
        wrapper: Wrapper,
        initialProps: { currentConversationId: conversationId },
      },
    );

    await waitFor(() => {
      expect(capturedSignal).toBeDefined();
    });

    rerender({
      currentConversationId: "bd5fd261-305e-44e2-9f60-3c05d3060f86",
    });

    expect(capturedSignal?.aborted).toBe(false);
    rerender({ currentConversationId: conversationId });

    releaseStream();
    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById).toEqual({});
    });
    expect(capturedSignal?.aborted).toBe(false);
    const history = queryClient.getQueryData<MessageHistoryCache>(
      conversationKeys.messages("user-1", conversationId),
    );
    expect(history?.pages.flatMap((page) => page.items)).toEqual([
      userMessage,
      assistantMessage,
    ]);
  });

  it("pauses on an interrupt and resumes the same run with a resume entry", async () => {
    streamMessageMock
      .mockImplementationOnce(() =>
        eventStream([runStartedEvent, budgetInterruptEvent]),
      )
      .mockImplementationOnce(successfulStream);

    useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { Wrapper } = createWrapper();

    const { result } = renderHook(
      () => useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(result.current.isAwaitingInput).toBe(true);
      expect(result.current.isBusy).toBe(true);
      expect(result.current.interrupts).toHaveLength(1);
    });

    await act(async () => {
      await result.current.resumeInterrupt(
        "budget-interrupt-1",
        "resolved",
        {
          action: "keep_budget",
        },
      );
    });

    await waitFor(() => {
      expect(streamMessageMock).toHaveBeenCalledTimes(2);
    });
    expect(streamMessageMock).toHaveBeenNthCalledWith(
      2,
      {
        kind: "resume",
        entry: {
          interruptId: "budget-interrupt-1",
          status: "resolved",
          payload: {
            action: "keep_budget",
          },
        },
      },
      conversationId,
      expect.objectContaining({
        signal: expect.any(AbortSignal),
      }),
    );

    await waitFor(() => {
      expect(useChatRuntimeStore.getState().runsById).toEqual({});
    });
  });

  it("retries a transient conversation-busy response", async () => {
    const busyError = Object.assign(
      new Error(
        'HTTP 409: {"detail":"Conversation is busy"}',
      ),
      { status: 409 },
    );
    streamMessageMock
      .mockImplementationOnce(() => failingStream(busyError))
      .mockImplementationOnce(successfulStream);

    useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { Wrapper } = createWrapper();

    renderHook(
      () => useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );

    await waitFor(
      () => {
        expect(streamMessageMock).toHaveBeenCalledTimes(2);
        expect(useChatRuntimeStore.getState().runsById).toEqual({});
      },
      { timeout: 2000 },
    );
  });

  it("ignores an in-flight send that returns after session reset", async () => {
    let releaseStream!: () => void;
    const streamGate = new Promise<void>((resolve) => {
      releaseStream = resolve;
    });
    streamMessageMock.mockImplementation(() =>
      gatedSuccessfulStream(streamGate),
    );
    useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { queryClient, Wrapper } = createWrapper();
    const invalidateSpy = vi.spyOn(
      queryClient,
      "invalidateQueries",
    );
    const onAuthRequired = vi.fn();

    const { unmount } = renderHook(
      () =>
        useChatRuntime(
          "user-1",
          conversationId,
          onAuthRequired,
        ),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(streamMessageMock).toHaveBeenCalledOnce();
    });

    useChatRuntimeStore.getState().clearAll();
    queryClient.clear();
    unmount();
    releaseStream();

    await act(async () => {
      await Promise.resolve();
    });

    expect(invalidateSpy).not.toHaveBeenCalled();
    expect(onAuthRequired).not.toHaveBeenCalled();
    expect(useChatRuntimeStore.getState().runsById).toEqual({});
  });

  it("ignores an in-flight send rejection after session reset", async () => {
    let releaseStream!: () => void;
    const streamGate = new Promise<void>((resolve) => {
      releaseStream = resolve;
    });
    streamMessageMock.mockImplementation(() =>
      gatedFailingStream(
        streamGate,
        new ApiError(401, "Unauthorized"),
      ),
    );
    useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const onAuthRequired = vi.fn();
    const { Wrapper } = createWrapper();
    const { unmount } = renderHook(
      () =>
        useChatRuntime(
          "user-1",
          conversationId,
          onAuthRequired,
        ),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(streamMessageMock).toHaveBeenCalledOnce();
    });

    useChatRuntimeStore.getState().clearAll();
    unmount();
    releaseStream();

    await act(async () => {
      await Promise.resolve();
    });

    expect(onAuthRequired).not.toHaveBeenCalled();
    expect(useChatRuntimeStore.getState().runsById).toEqual({});
  });

  it("marks the run failed when sending returns 404", async () => {
    streamMessageMock.mockImplementation(() =>
      failingStream(
        new ApiError(404, "Conversation not found"),
      ),
    );
    useChatRuntimeStore
      .getState()
      .enqueueConversationMessage(conversationId, "杭州玩两天");
    const { Wrapper } = createWrapper();

    const { result } = renderHook(
      () =>
        useChatRuntime(
          "user-1",
          conversationId,
          vi.fn(),
        ),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(
        Object.values(useChatRuntimeStore.getState().runsById)[0],
      ).toMatchObject({
        phase: "failed",
        content: "杭州玩两天",
        error: "This conversation is no longer available.",
      });
    });
    expect(result.current.historyState.status).not.toBe("idle");
  });

  it("loads older history pages in chronological order", async () => {
    const newestPage = {
      items: Array.from({ length: 20 }, (_, index) => ({
        id: `new-${index}`,
        conversationId,
        role: "user" as const,
        content: `Message ${index + 1}`,
        createdAt: "2026-11-09T00:00:00Z",
      })),
      hasMore: true,
      nextCursor: "older-cursor",
    };
    const olderPage = {
      items: [
        {
          id: "old-1",
          conversationId,
          role: "user" as const,
          content: "Oldest",
          createdAt: "2026-11-08T00:00:00Z",
        },
        {
          id: "old-2",
          conversationId,
          role: "assistant" as const,
          content: "Older reply",
          createdAt: "2026-11-08T00:01:00Z",
        },
      ],
      hasMore: false,
      nextCursor: null,
    };
    getConversationMessageListMock.mockImplementation(
      async (_id: string, { cursor }: { cursor?: string }) =>
        cursor === "older-cursor" ? olderPage : newestPage,
    );
    const { Wrapper } = createWrapper();

    const { result } = renderHook(
      () =>
        useChatRuntime(
          "user-1",
          conversationId,
          vi.fn(),
        ),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(result.current.messages).toHaveLength(20);
      expect(result.current.hasOlderMessages).toBe(true);
    });

    await act(async () => {
      await result.current.loadOlderMessages();
    });

    await waitFor(() => {
      expect(result.current.messages).toHaveLength(22);
    });
    expect(
      result.current.messages.slice(0, 2).map((message) => message.content),
    ).toEqual(["Oldest", "Older reply"]);
    expect(getConversationMessageListMock).toHaveBeenLastCalledWith(
      conversationId,
      { limit: 5, cursor: "older-cursor" },
    );
  });

  it("keeps loaded messages when the next history page fails", async () => {
    getConversationMessageListMock.mockImplementation(
      async (
        _id: string,
        { cursor }: { cursor?: string },
      ) => {
        if (cursor) {
          throw new ApiError(503, "Older history unavailable");
        }

        return {
          items: [
            {
              id: "message-1",
              conversationId,
              role: "assistant" as const,
              content: "Loaded message",
              createdAt: "2026-12-03T00:00:00Z",
            },
          ],
          hasMore: true,
          nextCursor: "older-cursor",
        };
      },
    );
    const { Wrapper } = createWrapper();
    const { result } = renderHook(
      () => useChatRuntime("user-1", conversationId, vi.fn()),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(result.current.messages).toHaveLength(1);
      expect(result.current.hasOlderMessages).toBe(true);
    });

    await act(async () => {
      await result.current.loadOlderMessages();
    });

    await waitFor(() => {
      expect(result.current.olderMessagesError).toBe(true);
      expect(result.current.messages).toHaveLength(1);
      expect(result.current.historyState.status).toBe("ready");
    });
  });

  it("expires authentication when history returns 401", async () => {
    getConversationMessageListMock.mockRejectedValue(
      new ApiError(401, "Unauthorized"),
    );
    const onAuthRequired = vi.fn();
    const { Wrapper } = createWrapper();

    renderHook(
      () =>
        useChatRuntime(
          "user-1",
          conversationId,
          onAuthRequired,
        ),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(onAuthRequired).toHaveBeenCalledOnce();
    });
  });

  it("exposes history errors without navigating away", async () => {
    getConversationMessageListMock.mockRejectedValue(
      new ApiError(404, "Conversation not found"),
    );
    const { Wrapper } = createWrapper();

    const { result } = renderHook(
      () =>
        useChatRuntime(
          "user-1",
          conversationId,
          vi.fn(),
        ),
      { wrapper: Wrapper },
    );

    await waitFor(() => {
      expect(result.current.historyState).toMatchObject({
        status: "error",
        error: expect.any(ApiError),
      });
    });
  });
});
