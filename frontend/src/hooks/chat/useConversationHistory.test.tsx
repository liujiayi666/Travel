import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/shared/api/client";

const { useConversationMessagesMock } = vi.hoisted(() => ({
  useConversationMessagesMock: vi.fn(),
}));

vi.mock("@/data-provider/Conversations", async (importOriginal) => {
  const actual = await importOriginal<typeof import("@/data-provider/Conversations")>();

  return {
    ...actual,
    useConversationMessages: useConversationMessagesMock,
  };
});

import { useConversationHistory } from "./useConversationHistory";

const userId = "user-1";
const conversationId = "conversation-1";
const message = {
  id: "message-1",
  conversationId,
  role: "user" as const,
  content: "杭州玩两天",
  createdAt: "2026-11-09T00:00:00Z",
};

const queryResult = (overrides: Record<string, unknown> = {}) => ({
  data: {
    pages: [{ items: [message], hasMore: true, nextCursor: "cursor-1" }],
    pageParams: [null],
  },
  isPending: false,
  isError: false,
  error: null,
  hasNextPage: true,
  isFetchingNextPage: false,
  isFetchNextPageError: false,
  refetch: vi.fn().mockResolvedValue(undefined),
  fetchNextPage: vi.fn().mockResolvedValue(undefined),
  ...overrides,
});

describe("useConversationHistory", () => {
  beforeEach(() => {
    useConversationMessagesMock.mockReset();
  });

  it("flattens history and exposes pagination and retry actions", () => {
    const query = queryResult();
    useConversationMessagesMock.mockReturnValue(query);

    const { result } = renderHook(() =>
      useConversationHistory({
        userId,
        conversationId,
        paused: true,
      }),
    );

    expect(useConversationMessagesMock).toHaveBeenCalledWith(userId, conversationId, {
      backgroundRefetch: "paused",
    });
    expect(result.current.messages).toEqual([message]);
    expect(result.current.historyState).toEqual({ status: "ready" });
    expect(result.current.hasOlderMessages).toBe(true);

    result.current.retryHistory();
    result.current.loadOlderMessages();
    expect(query.refetch).toHaveBeenCalledOnce();
    expect(query.fetchNextPage).toHaveBeenCalledOnce();
  });

  it("maps initial loading and empty-page failures to history states", () => {
    useConversationMessagesMock.mockReturnValue(queryResult({ data: undefined, isPending: true }));
    const { result, rerender } = renderHook(
      ({ failed }) =>
        useConversationHistory({
          userId,
          conversationId,
          paused: false,
          ...(failed ? { onAuthRequired: vi.fn() } : {}),
        }),
      { initialProps: { failed: false } },
    );

    expect(result.current.historyState).toEqual({ status: "loading" });

    useConversationMessagesMock.mockReturnValue(
      queryResult({
        data: undefined,
        isPending: false,
        isError: true,
        error: new Error("history unavailable"),
      }),
    );
    rerender({ failed: true });

    expect(result.current.historyState).toEqual({
      status: "error",
      error: expect.any(Error),
    });
  });

  it("requests authentication for a history 401", async () => {
    const onAuthRequired = vi.fn();
    useConversationMessagesMock.mockReturnValue(
      queryResult({
        data: undefined,
        isError: true,
        error: new ApiError(401, "Sign in again"),
      }),
    );

    renderHook(() =>
      useConversationHistory({
        userId,
        conversationId,
        paused: false,
        onAuthRequired,
      }),
    );

    await waitFor(() => expect(onAuthRequired).toHaveBeenCalledOnce());
  });
});
