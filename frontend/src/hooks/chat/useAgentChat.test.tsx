import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, renderHook, waitFor } from "@testing-library/react";
import { EventType } from "@ag-ui/core";
import { from, NEVER } from "rxjs";
import type { ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { applyAgUiEvent, claimForSending, enqueueRun, useChatRuntimeStore } from "@/store/chat";

import { getRunAbortController } from "./runAbortControllers";
import { useAgentChat } from "./useAgentChat";

const { streamMessageMock } = vi.hoisted(() => ({
  streamMessageMock: vi.fn(),
}));

vi.mock("@/data-provider/Conversations/requests", () => ({
  streamMessage: streamMessageMock,
}));

const userId = "user-1";
const conversationId = "conversation-1";

const createHarness = () => {
  const queryClient = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  const launcher = {
    createConversation: vi.fn(),
    navigateToConversation: vi.fn(),
  };
  const onAuthRequired = vi.fn();
  const Wrapper = ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={queryClient}>{children}</QueryClientProvider>
  );

  return {
    ...renderHook(
      () =>
        useAgentChat({
          userId,
          conversationId,
          launcher,
          onAuthRequired,
        }),
      { wrapper: Wrapper },
    ),
    launcher,
    onAuthRequired,
  };
};

const currentRun = () => Object.values(useChatRuntimeStore.getState().runsById)[0];

describe("useAgentChat", () => {
  beforeEach(() => {
    useChatRuntimeStore.getState().dispatch({ type: "clearAll" });
    streamMessageMock.mockReset();
  });

  it("keeps buffered partial text and releases the controller on RUN_ERROR", async () => {
    streamMessageMock.mockReturnValue(
      from([
        {
          type: EventType.RUN_STARTED,
          threadId: conversationId,
          runId: "server-run-1",
        },
        {
          type: EventType.TEXT_MESSAGE_CONTENT,
          messageId: "assistant-message",
          delta: "先去西湖。",
        },
        {
          type: EventType.RUN_ERROR,
          code: "provider_error",
          message: "generation failed",
        },
      ]),
    );
    const { result } = createHarness();

    await act(async () => {
      expect(await result.current.submitMessage("杭州玩两天")).toBe(true);
    });

    await waitFor(() => {
      expect(currentRun()).toMatchObject({
        phase: "failed",
        streamingText: "先去西湖。",
        error: "generation failed",
      });
      expect(getRunAbortController(currentRun().id)).toBeNull();
    });
  });

  it("aborts the active request and releases its controller when cancelled", async () => {
    streamMessageMock.mockReturnValue(NEVER);
    const { result } = createHarness();

    await act(async () => {
      expect(await result.current.submitMessage("杭州玩两天")).toBe(true);
    });

    await waitFor(() => {
      expect(currentRun()?.phase).toBe("sending");
      expect(result.current.activeAbortController).not.toBeNull();
    });

    const controller = result.current.activeAbortController;
    act(() => {
      expect(result.current.cancelRun()).toBe(true);
    });

    expect(controller?.signal.aborted).toBe(true);
    expect(currentRun().phase).toBe("cancelled");
    expect(getRunAbortController(currentRun().id)).toBeNull();
  });

  it("resumes an interrupt with the public ResumeEntry contract", async () => {
    useChatRuntimeStore.getState().dispatch(
      enqueueRun({
        runId: "run-1",
        conversationId,
        content: "杭州玩两天",
      }),
    );
    useChatRuntimeStore.getState().dispatch(claimForSending("run-1"));
    useChatRuntimeStore.getState().dispatch(
      applyAgUiEvent({
        runId: "run-1",
        conversationId,
        event: {
          type: EventType.RUN_STARTED,
          threadId: conversationId,
          runId: "server-run-1",
        },
      }),
    );
    useChatRuntimeStore.getState().dispatch(
      applyAgUiEvent({
        runId: "run-1",
        conversationId,
        event: {
          type: EventType.RUN_FINISHED,
          threadId: conversationId,
          runId: "server-run-1",
          outcome: {
            type: "interrupt",
            interrupts: [
              {
                id: "budget-interrupt-1",
                reason: "budget_conflict",
                message: "预算不足",
              },
            ],
          },
        },
      }),
    );
    streamMessageMock.mockReturnValue(
      from([
        {
          type: EventType.RUN_ERROR,
          code: "test_finished",
          message: "resume captured",
        },
      ]),
    );
    const { result } = createHarness();
    const entry = {
      interruptId: "budget-interrupt-1",
      status: "resolved" as const,
      payload: { action: "keep_budget" },
    };

    await act(async () => {
      expect(await result.current.resumeInterrupt(entry)).toBe(true);
    });

    expect(streamMessageMock).toHaveBeenCalledWith({ kind: "resume", entry }, conversationId, {
      signal: expect.any(AbortSignal),
    });
  });
});
