import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import {
  MemoryRouter,
  Route,
  Routes,
  useLocation,
} from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ChatRoute } from "./ChatRoute";

vi.mock("@/components/auth/AuthContext", () => ({
  useAuth: () => ({
    status: "authenticated",
    user: {
      id: "user-1",
      displayName: "gaga",
      email: "gaga@example.com",
      createdAt: "2026-11-09T00:00:00Z",
    },
  }),
  useAuthActions: () => ({
    expireSession: vi.fn(),
  }),
}));

vi.mock("@/components/common/Modal/ModalContext", () => ({
  useModal: () => ({ actions: { open: vi.fn() } }),
}));

vi.mock("@/components/chat", () => ({
  ChatSession: ({
    conversationId,
    invalidConversationId,
    title,
  }: {
    conversationId: string | null;
    invalidConversationId?: boolean;
    title?: string;
  }) => (
    <>
      <p data-testid="conversation-id">
        {conversationId ?? "new-chat"}
      </p>
      <p data-testid="invalid-conversation-id">
        {String(invalidConversationId)}
      </p>
      <p data-testid="chat-title">{title}</p>
    </>
  ),
}));

const LocationProbe = () => {
  const location = useLocation();
  return (
    <p data-testid="location">
      {location.pathname}
      {location.search}
    </p>
  );
};

const renderPage = (entry: string) =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={[entry]}>
        <Routes>
          <Route
            path="/chat"
            element={
              <>
                <ChatRoute />
                <LocationProbe />
              </>
            }
          />
          <Route
            path="/chat/:conversationId"
            element={
              <>
                <ChatRoute />
                <LocationProbe />
              </>
            }
          />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );

describe("ChatRoute", () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it("passes a valid conversation UUID to ChatSession", () => {
    const conversationId =
      "19b20fdc-511c-4f9c-8d7e-3b8d7d85f8c0";

    renderPage(`/chat/${conversationId}`);

    expect(screen.getByTestId("conversation-id")).toHaveTextContent(
      conversationId,
    );
    expect(screen.getByTestId("chat-title")).toHaveTextContent("Chat");
  });

  it("keeps an invalid chat value and renders a load error", () => {
    renderPage("/chat/invalid");

    expect(screen.getByTestId("location").textContent).toBe(
      "/chat/invalid",
    );
    expect(
      screen.getByTestId("invalid-conversation-id"),
    ).toHaveTextContent("true");
  });
});
