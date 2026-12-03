import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router";
import { beforeEach, describe, expect, it, vi } from "vitest";

import composeIconUrl from "../../../../../assets/icons/compose.svg?url";
import { Sidebar } from "./Sidebar";
import type { RecentChatsState } from "./Sidebar.types";
import { useResponsiveNavigationStore } from "@/store/layout";
import scrollbarStyles from "@/shared/styles/scrollbar.module.css";

const renderSidebar = (recentChats: RecentChatsState) =>
  render(
    <MemoryRouter>
      <Sidebar
        navigation={[
          {
            id: "new chat",
            label: "New Chat",
            iconSrc: composeIconUrl,
            href: "/chat",
          },
        ]}
        activeNavigationId="new chat"
        recentChats={recentChats}
        activeChatId={null}
        account={{
          name: "Jamie Lee",
          detail: "jamie@example.com",
          initials: "J",
        }}
        accountMenuItems={[
          {
            id: "sign-out",
            label: "Sign out",
            onSelect: vi.fn(),
          },
        ]}
      />
    </MemoryRouter>,
  );

describe("Sidebar recent chats", () => {
  beforeEach(() => {
    useResponsiveNavigationStore.setState({
      layoutMode: "desktop",
      isOpen: false,
      isSidebarCollapsed: false,
    });
  });

  it("shows an actionable empty state", () => {
    renderSidebar({
      status: "ready",
      chats: [],
      emptyMessage: "Start a new chat to see it here.",
    });

    expect(
      screen.getByText("Start a new chat to see it here."),
    ).toBeInTheDocument();
    const brand = document.querySelector('[data-sidebar-header="true"]');
    const workspace = document.querySelector(
      '[data-sidebar-workspace="true"]',
    );
    const recentScroll = document.querySelector(
      '[data-sidebar-scroll="recent-chats"]',
    );

    expect(brand?.parentElement).not.toHaveClass(
      scrollbarStyles.scrollbar,
    );
    expect(recentScroll).toHaveClass(scrollbarStyles.scrollbar);
    expect(recentScroll?.contains(workspace)).toBe(false);
  });

  it("announces loading and error states", () => {
    const { rerender } = renderSidebar({ status: "loading" });

    expect(screen.getByRole("status")).toHaveTextContent(
      "Loading recent chats",
    );

    rerender(
      <MemoryRouter>
        <Sidebar
          navigation={[]}
          activeNavigationId=""
          recentChats={{ status: "error" }}
          activeChatId={null}
          account={{
            name: "Jamie Lee",
            detail: "jamie@example.com",
            initials: "J",
          }}
          accountMenuItems={[]}
        />
      </MemoryRouter>,
    );

    expect(screen.getByRole("alert")).toHaveTextContent(
      "Could not load recent chats",
    );
  });

  it("expands from the icon rail and opens recent chats", async () => {
    const user = userEvent.setup();
    useResponsiveNavigationStore.setState({
      layoutMode: "desktop",
      isSidebarCollapsed: true,
    });

    renderSidebar({
      status: "ready",
      chats: [
        {
          id: "kyoto",
          label: "Kyoto itinerary",
          href: "/chat/kyoto",
        },
      ],
      emptyMessage: "Start a new chat to see it here.",
    });

    expect(
      screen.getByRole("button", { name: "Expand sidebar" }),
    ).toBeInTheDocument();
    await user.click(
      screen.getByRole("button", { name: "Recent chats" }),
    );
    expect(
      screen.getByRole("link", { name: "Kyoto itinerary" }),
    ).toBeInTheDocument();

    await user.keyboard("{Escape}");
    await user.click(
      screen.getByRole("button", { name: "Expand sidebar" }),
    );

    expect(
      screen.getByRole("button", { name: "Collapse sidebar" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Travel Copilot")).toBeInTheDocument();
  });

  it("uses the collapsed rail UI in compact mode", async () => {
    const user = userEvent.setup();
    useResponsiveNavigationStore.setState({
      layoutMode: "compact",
      isSidebarCollapsed: true,
    });

    renderSidebar({
      status: "ready",
      chats: [],
      emptyMessage: "Start a new chat to see it here.",
    });

    expect(
      screen.queryByRole("button", { name: "Collapse sidebar" }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Expand sidebar" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Recent chats" }),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Expand sidebar" }),
    );
    expect(
      screen.getByRole("button", { name: "Collapse sidebar" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Travel Copilot")).toBeInTheDocument();
    expect(useResponsiveNavigationStore.getState().isOpen).toBe(false);
  });
});
