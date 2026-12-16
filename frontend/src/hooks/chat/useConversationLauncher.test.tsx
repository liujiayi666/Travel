import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { useLayoutEffect, type ReactNode } from "react";
import { MemoryRouter, useLocation } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { conversationKeys } from "@/data-provider/Conversations";

const { createConversationMock } = vi.hoisted(() => ({
  createConversationMock: vi.fn(),
}));

vi.mock("@/data-provider/Conversations/requests", () => ({
  createConversation: createConversationMock,
  getConversationList: vi.fn().mockResolvedValue([]),
  getConversationMessageList: vi.fn(),
  streamMessage: vi.fn(),
}));

import { useConversationLauncher } from "./useConversationLauncher";

const userId = "user-1";
const conversation = {
  id: "conversation-1",
  title: "杭州玩两天",
  createdAt: "2026-11-09T00:00:00Z",
  updatedAt: "2026-11-09T00:00:00Z",
};

describe("useConversationLauncher", () => {
  beforeEach(() => {
    createConversationMock.mockReset();
  });

  it("creates with the caller signal, invalidates the list, and navigates", async () => {
    createConversationMock.mockResolvedValue(conversation);
    const queryClient = new QueryClient();
    const invalidate = vi.spyOn(queryClient, "invalidateQueries");
    let pathname = "";
    const LocationProbe = () => {
      const location = useLocation();

      useLayoutEffect(() => {
        pathname = location.pathname;
      }, [location.pathname]);

      return null;
    };
    const Wrapper = ({ children }: { children: ReactNode }) => (
      <QueryClientProvider client={queryClient}>
        <MemoryRouter initialEntries={["/chat"]}>
          <LocationProbe />
          {children}
        </MemoryRouter>
      </QueryClientProvider>
    );
    const { result } = renderHook(() => useConversationLauncher({ userId }), { wrapper: Wrapper });
    const signal = new AbortController().signal;

    await act(async () => {
      await expect(
        result.current.createConversation({
          content: "杭州玩两天",
          signal,
        }),
      ).resolves.toEqual(conversation);
    });

    expect(createConversationMock).toHaveBeenCalledWith({ message: "杭州玩两天" }, { signal });
    expect(invalidate).toHaveBeenCalledWith({
      queryKey: conversationKeys.lists(userId),
    });

    act(() => {
      result.current.navigateToConversation(conversation.id);
    });
    await waitFor(() => {
      expect(pathname).toBe(`/chat/${conversation.id}`);
    });
  });
});
