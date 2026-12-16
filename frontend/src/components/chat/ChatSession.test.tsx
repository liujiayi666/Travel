import type { AuthState } from "@/components/auth";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiError } from "@/shared/api/client";
import { ChatDraftProvider } from "./draft/ChatDraftProvider";
import { ChatSession } from "./ChatSession";

const { agentMock, historyMock, launcherMock } = vi.hoisted(() => ({
  agentMock: vi.fn(),
  historyMock: vi.fn(),
  launcherMock: vi.fn(),
}));

vi.mock("@/hooks/chat", () => ({
  useAgentChat: agentMock,
  useConversationHistory: historyMock,
  useConversationLauncher: launcherMock,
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

const makeRuntime = (overrides: Record<string, any> = {}) => {
  const run = overrides.run ?? null;
  const phase = run?.phase;
  const isCancellable = Boolean(run && phase !== "failed" && phase !== "cancelled");
  const agent = {
    activeRunId: run?.id ?? null,
    activeAbortController: null,
    runStatus: run
      ? {
          kind: phase,
          runId: run.id,
          content: run.content,
          streamingText: overrides.streamingText ?? run.streamingText ?? "",
          toolActivities: run.toolActivities ?? [],
          activeStepLabel: run.activeStepLabel ?? null,
          agentRunId: run.agentRunId ?? (phase === "sending" ? "agent-run-1" : null),
          interrupts: run.interrupts ?? [],
          error: run.error ?? null,
        }
      : { kind: "idle" },
    isBusy: overrides.isBusy ?? isCancellable,
    isSending:
      overrides.isSending ??
      ["creating-conversation", "awaiting-send", "sending", "syncing-history"].includes(phase),
    isAwaitingInput: overrides.isAwaitingInput ?? phase === "awaiting-input",
    syncFailed: overrides.syncFailed ?? phase === "sync-failed",
    submitMessage: overrides.submitMessage ?? vi.fn().mockResolvedValue(true),
    resumeInterrupt: overrides.resumeInterrupt ?? vi.fn().mockResolvedValue(true),
    cancelRun: overrides.stop ?? vi.fn(),
    retrySync: overrides.retrySync ?? vi.fn(),
  };
  const history = {
    messages: overrides.messages ?? [],
    historyState: overrides.historyState ?? { status: "ready" },
    retryHistory: overrides.retryHistory ?? vi.fn().mockResolvedValue(undefined),
    hasOlderMessages: overrides.hasOlderMessages ?? false,
    isLoadingOlderMessages: overrides.isLoadingOlderMessages ?? false,
    olderMessagesError: overrides.olderMessagesError ?? false,
    loadOlderMessages: overrides.loadOlderMessages ?? vi.fn().mockResolvedValue(undefined),
  };

  return {
    agent,
    history,
    ...agent,
    ...history,
    stop: agent.cancelRun,
  };
};

const mockRuntime = (overrides: Record<string, any> = {}) => {
  const runtime = makeRuntime(overrides);
  agentMock.mockReturnValue(runtime.agent);
  historyMock.mockReturnValue(runtime.history);
  return runtime;
};

const renderChatSession = (
  auth: AuthState = authenticatedState,
  conversationId: string | null = "conversation-1",
) => {
  const onAuthRequired = vi.fn();

  render(
    <ChatDraftProvider currentUserId="user-1">
      <ChatSession conversationId={conversationId} auth={auth} onAuthRequired={onAuthRequired} />
    </ChatDraftProvider>,
  );

  return {
    onAuthRequired,
    input: screen.getByLabelText("Describe your trip"),
  };
};

describe("ChatSession", () => {
  beforeEach(() => {
    agentMock.mockReset();
    historyMock.mockReset();
    launcherMock.mockReset();
    launcherMock.mockReturnValue({
      createConversation: vi.fn().mockResolvedValue({ id: "conversation-1" }),
      navigateToConversation: vi.fn(),
    });
    const defaults = makeRuntime();
    agentMock.mockReturnValue(defaults.agent);
    historyMock.mockReturnValue(defaults.history);
  });

  it("submits through the runtime and clears the draft", async () => {
    const user = userEvent.setup();
    const runtime = mockRuntime();
    const view = renderChatSession();

    await user.type(view.input, "杭州周末去哪玩？");
    await user.click(screen.getByRole("button", { name: "Start planning" }));

    expect(runtime.submitMessage).toHaveBeenCalledWith("杭州周末去哪玩？");
    expect(view.input).toHaveValue("");
  });

  it("renders server history", () => {
    mockRuntime({
      messages: [
        { role: "user", content: "杭州玩两天" },
        { role: "assistant", content: "先去西湖。" },
      ],
    });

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
    mockRuntime({
      hasOlderMessages: true,
      loadOlderMessages,
    });

    renderChatSession();
    await user.click(screen.getByRole("button", { name: "Load older messages" }));

    expect(loadOlderMessages).toHaveBeenCalledOnce();
  });

  it("shows the welcome message only for an empty new chat", () => {
    renderChatSession(authenticatedState, null);

    expect(screen.getByText("Hi, gaga. Where are you thinking of going?")).toBeInTheDocument();
    expect(document.querySelector('[data-chat-layout="empty"]')).toBeInTheDocument();
  });

  it("does not show the welcome message for an empty existing conversation", () => {
    renderChatSession();

    expect(
      screen.queryByText("Hi, gaga. Where are you thinking of going?"),
    ).not.toBeInTheDocument();
    expect(document.querySelector('[data-chat-layout="conversation"]')).toBeInTheDocument();
  });

  it("renders a pending user message while sending", () => {
    mockRuntime({
      run: {
        id: "run-1",
        conversationId: "conversation-1",
        content: "杭州玩两天",
        phase: "sending",
        error: null,
      },
      isBusy: true,
      isSending: true,
    });

    renderChatSession();

    expect(screen.getByText("杭州玩两天")).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Thinking…");
    expect(screen.getByRole("button", { name: "Stop generating" })).toBeEnabled();
    expect(document.querySelector('[data-chat-layout="empty"]')).not.toBeInTheDocument();
  });

  it("shows the active planner step while waiting for a response", () => {
    mockRuntime({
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
    });

    renderChatSession();

    expect(screen.getByRole("status")).toHaveTextContent("Planning your itinerary…");
  });

  it("renders streamed assistant text without the waiting placeholder", () => {
    mockRuntime({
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

    renderChatSession();

    expect(screen.getByText("杭州玩两天")).toBeInTheDocument();
    expect(screen.getByText("先去西湖。")).toBeInTheDocument();
    expect(screen.queryByRole("status")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Stop generating" })).toBeEnabled();
  });

  it("renders a budget conflict card and submits the chosen decision", async () => {
    const user = userEvent.setup();
    const runtime = mockRuntime({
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
    });
    const view = renderChatSession();

    expect(screen.getByText("Budget decision required")).toBeInTheDocument();
    expect(screen.getByText("5000 CNY")).toBeInTheDocument();
    expect(view.input).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Keep budget" }));

    expect(runtime.resumeInterrupt).toHaveBeenCalledWith({
      interruptId: "budget-interrupt-1",
      status: "resolved",
      payload: {
        action: "keep_budget",
      },
    });
  });

  it("stops the active stream from the Composer", async () => {
    const user = userEvent.setup();
    const runtime = mockRuntime({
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
    const view = renderChatSession();

    await user.click(screen.getByRole("button", { name: "Stop generating" }));

    expect(runtime.stop).toHaveBeenCalledOnce();
    expect(runtime.submitMessage).not.toHaveBeenCalled();
    expect(view.input).toBeDisabled();
  });

  it("re-enables the Composer after generation is cancelled", () => {
    mockRuntime({
      run: {
        id: "run-1",
        conversationId: "conversation-1",
        content: "杭州玩两天",
        phase: "cancelled",
        error: null,
        streamingText: "先去西湖。",
      },
      streamingText: "先去西湖。",
    });
    const view = renderChatSession();

    expect(screen.getByText("先去西湖。")).toBeInTheDocument();
    expect(view.input).toBeEnabled();
    expect(screen.queryByRole("button", { name: "Stop generating" })).not.toBeInTheDocument();
  });

  it("opens authentication without calling the runtime when anonymous", async () => {
    const user = userEvent.setup();
    const runtime = mockRuntime();
    const view = renderChatSession({ status: "anonymous" });

    await user.type(view.input, "杭州玩两天");
    await user.click(screen.getByRole("button", { name: "Start planning" }));

    expect(view.onAuthRequired).toHaveBeenCalledOnce();
    expect(runtime.submitMessage).not.toHaveBeenCalled();
    expect(view.input).toHaveValue("杭州玩两天");
  });

  it("restores a failed run into the draft", async () => {
    mockRuntime({
      run: {
        id: "run-1",
        conversationId: "conversation-1",
        content: "杭州玩两天",
        phase: "failed",
        error: "Language model request timed out",
        streamingText: "先去西湖。",
      },
      error: "Language model request timed out",
    });

    const view = renderChatSession();

    expect(await screen.findByText("Language model request timed out")).toBeInTheDocument();
    expect(
      screen.getByText("Message not sent. Your draft is restored so you can edit and try again."),
    ).toBeInTheDocument();
    expect(view.input).toHaveValue("杭州玩两天");
    expect(screen.getByText("先去西湖。")).toBeInTheDocument();
  });

  it("offers history refresh without restoring the draft after sync failure", async () => {
    const user = userEvent.setup();
    const runtime = mockRuntime({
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
    const view = renderChatSession();

    expect(screen.getByText("杭州玩两天")).toBeInTheDocument();
    expect(screen.getByText("history unavailable")).toBeInTheDocument();
    expect(view.input).toHaveValue("");

    await user.click(screen.getByRole("button", { name: "Refresh conversation" }));

    expect(runtime.retrySync).toHaveBeenCalledOnce();
  });

  it("shows one history error state and retries without changing the URL", async () => {
    const user = userEvent.setup();
    const retryHistory = vi.fn().mockResolvedValue(undefined);
    mockRuntime({
      historyState: {
        status: "error",
        error: new ApiError(404, "Conversation not found"),
      },
      retryHistory,
    });

    renderChatSession();

    expect(screen.getByText("Could not load this conversation.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Start planning" })).toBeDisabled();

    await user.click(screen.getByRole("button", { name: "Try again" }));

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

    expect(screen.getByText("Could not load this conversation.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Try again" })).not.toBeInTheDocument();
  });
});
