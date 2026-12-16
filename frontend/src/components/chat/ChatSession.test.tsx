import type { AuthState } from "@/components/auth";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/shared/api/client";
import { ChatDraftProvider } from "./draft/ChatDraftProvider";
import { ChatSession } from "./ChatSession";

const { runtimeMock } = vi.hoisted(() => ({
  runtimeMock: vi.fn(),
}));

vi.mock("@/hooks/chat", () => ({
  useChatRuntime: runtimeMock,
}));

const authenticatedState: AuthState = {
  status: "authenticated",
  user: {
    id: "user-1",
    displayName: "gaga",
    email: "gaga@example.com",
    createdAt: "2026-11-03T00:00:00Z",
  },
};

const makeRuntime = (overrides: Record<string, unknown> = {}) => ({
  run: null,
  messages: [],
  historyState: { status: "ready" },
  retryHistory: vi.fn().mockResolvedValue(undefined),
  hasOlderMessages: false,
  isLoadingOlderMessages: false,
  olderMessagesError: false,
  loadOlderMessages: vi.fn().mockResolvedValue(undefined),
  isBusy: false,
  isSending: false,
  isAwaitingInput: false,
  interrupts: [],
  syncFailed: false,
  error: null,
  streamingText: "",
  submitMessage: vi.fn().mockResolvedValue(true),
  resumeInterrupt: vi.fn().mockResolvedValue(true),
  stop: vi.fn(),
  retrySync: vi.fn(),
  ...overrides,
});

const renderChatSession = (
  auth: AuthState = authenticatedState,
  conversationId: string | null = "conversation-1",
) => {
  const onAuthRequired = vi.fn();

  render(
    <ChatDraftProvider currentUserId="user-1">
      <ChatSession
        conversationId={conversationId}
        auth={auth}
        onAuthRequired={onAuthRequired}
      />
    </ChatDraftProvider>,
  );

  return {
    onAuthRequired,
    input: screen.getByLabelText("Describe your trip"),
  };
};

describe("ChatSession", () => {
  beforeEach(() => {
    runtimeMock.mockReset();
    runtimeMock.mockReturnValue(makeRuntime());
  });

  it("submits through the runtime and clears the draft", async () => {
    const user = userEvent.setup();
    const runtime = makeRuntime();
    runtimeMock.mockReturnValue(runtime);
    const view = renderChatSession();

    await user.type(view.input, "杭州周末去哪玩？");
    await user.click(screen.getByRole("button", { name: "Start planning" }));

    expect(runtime.submitMessage).toHaveBeenCalledWith(
      "杭州周末去哪玩？",
    );
    expect(view.input).toHaveValue("");
  });

  it("renders server history", () => {
    runtimeMock.mockReturnValue(
      makeRuntime({
        messages: [
          { role: "user", content: "杭州玩两天" },
          { role: "assistant", content: "先去西湖。" },
        ],
      }),
    );

    renderChatSession();

    expect(screen.getByText("杭州玩两天")).toBeInTheDocument();
    expect(screen.getByText("先去西湖。")).toBeInTheDocument();
    expect(
      screen.queryByText("Hi, gaga. Where are you thinking of going?"),
    ).not.toBeInTheDocument();
  });

  it("loads older history on demand", async () => {
    const user = userEvent.setup();
    const loadOlderMessages = vi.fn().mockResolvedValue(undefined);
    runtimeMock.mockReturnValue(
      makeRuntime({
        hasOlderMessages: true,
        loadOlderMessages,
      }),
    );

    renderChatSession();
    await user.click(
      screen.getByRole("button", { name: "Load older messages" }),
    );

    expect(loadOlderMessages).toHaveBeenCalledOnce();
  });

  it("shows the welcome message only for an empty new chat", () => {
    renderChatSession(authenticatedState, null);

    expect(
      screen.getByText("Hi, gaga. Where are you thinking of going?"),
    ).toBeInTheDocument();
    expect(
      document.querySelector('[data-chat-layout="empty"]'),
    ).toBeInTheDocument();
  });

  it("does not show the welcome message for an empty existing conversation", () => {
    renderChatSession();

    expect(
      screen.queryByText("Hi, gaga. Where are you thinking of going?"),
    ).not.toBeInTheDocument();
    expect(
      document.querySelector('[data-chat-layout="conversation"]'),
    ).toBeInTheDocument();
  });

  it("renders a pending user message while sending", () => {
    runtimeMock.mockReturnValue(
      makeRuntime({
        run: {
          id: "run-1",
          conversationId: "conversation-1",
          content: "杭州玩两天",
          phase: "sending",
          error: null,
        },
        isBusy: true,
        isSending: true,
      }),
    );

    renderChatSession();

    expect(screen.getByText("杭州玩两天")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Thinking…");
    expect(
      screen.getByRole("button", { name: "Stop generating" }),
    ).toBeEnabled();
    expect(
      document.querySelector('[data-chat-layout="empty"]'),
    ).not.toBeInTheDocument();
  });

  it("shows the active planner step while waiting for a response", () => {
    runtimeMock.mockReturnValue(
      makeRuntime({
        run: {
          id: "run-1",
          conversationId: "conversation-1",
          content: "北京到云南",
          phase: "sending",
          error: null,
          streamingText: "",
          activeStepLabel: "Planning your itinerary…",
        },
        streamingText: "",
        isBusy: true,
        isSending: true,
      }),
    );

    renderChatSession();

    expect(screen.getByRole("status")).toHaveTextContent(
      "Planning your itinerary…",
    );
  });

  it("renders streamed assistant text without the waiting placeholder", () => {
    runtimeMock.mockReturnValue(
      makeRuntime({
        run: {
          id: "run-1",
          conversationId: "conversation-1",
          content: "杭州玩两天",
          phase: "sending",
          error: null,
          streamingText: "先去西湖。",
        },
        streamingText: "先去西湖。",
        isBusy: true,
        isSending: true,
      }),
    );

    renderChatSession();

    expect(screen.getByText("杭州玩两天")).toBeInTheDocument();
    expect(screen.getByText("先去西湖。")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Stop generating" }),
    ).toBeEnabled();
  });

  it("renders a budget conflict card and submits the chosen decision", async () => {
    const user = userEvent.setup();
    const runtime = makeRuntime({
      run: {
        id: "run-1",
        conversationId: "conversation-1",
        content: "帮我规划成都三天",
        phase: "awaiting-input",
        error: null,
        streamingText: "",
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
      isBusy: true,
      isAwaitingInput: true,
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
    });
    runtimeMock.mockReturnValue(runtime);
    const view = renderChatSession();

    expect(
      screen.getByText("Budget decision required"),
    ).toBeInTheDocument();
    expect(screen.getByText("5000 CNY")).toBeInTheDocument();
    expect(view.input).toBeDisabled();

    await user.click(
      screen.getByRole("button", {
        name: "Keep budget",
      }),
    );

    expect(runtime.resumeInterrupt).toHaveBeenCalledWith(
      "budget-interrupt-1",
      "resolved",
      {
        action: "keep_budget",
      },
    );
  });

  it("stops the active stream from the Composer", async () => {
    const user = userEvent.setup();
    const runtime = makeRuntime({
      run: {
        id: "run-1",
        conversationId: "conversation-1",
        content: "杭州玩两天",
        phase: "sending",
        error: null,
        streamingText: "先去西湖。",
      },
      streamingText: "先去西湖。",
      isBusy: true,
      isSending: true,
    });
    runtimeMock.mockReturnValue(runtime);
    const view = renderChatSession();

    await user.click(screen.getByRole("button", { name: "Stop generating" }));

    expect(runtime.stop).toHaveBeenCalledOnce();
    expect(runtime.submitMessage).not.toHaveBeenCalled();
    expect(view.input).toBeDisabled();
  });

  it("re-enables the Composer after generation is cancelled", () => {
    runtimeMock.mockReturnValue(
      makeRuntime({
        run: {
          id: "run-1",
          conversationId: "conversation-1",
          content: "杭州玩两天",
          phase: "cancelled",
          error: null,
          streamingText: "先去西湖。",
        },
        streamingText: "先去西湖。",
      }),
    );
    const view = renderChatSession();

    expect(screen.getByText("先去西湖。")).toBeInTheDocument();
    expect(view.input).toBeEnabled();
    expect(
      screen.queryByRole("button", { name: "Stop generating" }),
    ).not.toBeInTheDocument();
  });

  it("opens authentication without calling the runtime when anonymous", async () => {
    const user = userEvent.setup();
    const runtime = makeRuntime();
    runtimeMock.mockReturnValue(runtime);
    const view = renderChatSession({ status: "anonymous" });

    await user.type(view.input, "杭州玩两天");
    await user.click(screen.getByRole("button", { name: "Start planning" }));

    expect(view.onAuthRequired).toHaveBeenCalledOnce();
    expect(runtime.submitMessage).not.toHaveBeenCalled();
    expect(view.input).toHaveValue("杭州玩两天");
  });

  it("restores a failed run into the draft", async () => {
    runtimeMock.mockReturnValue(
      makeRuntime({
        run: {
          id: "run-1",
          conversationId: "conversation-1",
          content: "杭州玩两天",
          phase: "failed",
          error: "Language model request timed out",
        },
        error: "Language model request timed out",
      }),
    );

    const view = renderChatSession();

    expect(
      await screen.findByText("Language model request timed out"),
    ).toBeInTheDocument();
    expect(
      screen.getByText(
        "Message not sent. Your draft is restored so you can edit and try again.",
      ),
    ).toBeInTheDocument();
    expect(view.input).toHaveValue("杭州玩两天");
  });

  it("offers history refresh without restoring the draft after sync failure", async () => {
    const user = userEvent.setup();
    const runtime = makeRuntime({
      run: {
        id: "run-1",
        conversationId: "conversation-1",
        content: "杭州玩两天",
        phase: "sync-failed",
        error: "history unavailable",
      },
      isBusy: true,
      syncFailed: true,
      error: "history unavailable",
    });
    runtimeMock.mockReturnValue(runtime);
    const view = renderChatSession();

    expect(screen.getByText("杭州玩两天")).toBeInTheDocument();
    expect(screen.getByText("history unavailable")).toBeInTheDocument();
    expect(view.input).toHaveValue("");

    await user.click(
      screen.getByRole("button", { name: "Refresh conversation" }),
    );

    expect(runtime.retrySync).toHaveBeenCalledOnce();
  });

  it("shows one history error state and retries without changing the URL", async () => {
    const user = userEvent.setup();
    const retryHistory = vi.fn().mockResolvedValue(undefined);
    runtimeMock.mockReturnValue(
      makeRuntime({
        historyState: {
          status: "error",
          error: new ApiError(404, "Conversation not found"),
        },
        retryHistory,
      }),
    );

    renderChatSession();

    expect(
      screen.getByText("Could not load this conversation."),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Start planning" }),
    ).toBeDisabled();

    await user.click(
      screen.getByRole("button", { name: "Try again" }),
    );

    expect(retryHistory).toHaveBeenCalledOnce();
  });

  it("shows the same error without retry for an invalid conversation id", () => {
    render(
      <ChatDraftProvider currentUserId="user-1">
        <ChatSession
          conversationId={null}
          invalidConversationId
          auth={authenticatedState}
          onAuthRequired={vi.fn()}
        />
      </ChatDraftProvider>,
    );

    expect(
      screen.getByText("Could not load this conversation."),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Try again" }),
    ).not.toBeInTheDocument();
  });
});
