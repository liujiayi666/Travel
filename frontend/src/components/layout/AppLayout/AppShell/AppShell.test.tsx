import {
  act,
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "./AppShell";
import { useResponsiveNavigationStore } from "@/store/layout";

type TestLayoutMode = "mobile" | "compact" | "desktop";

function installMatchMedia(initialMode: TestLayoutMode) {
  let mobile = initialMode === "mobile";
  let desktop = initialMode === "desktop";
  const listeners = new Set<(event: MediaQueryListEvent) => void>();

  vi.spyOn(window, "matchMedia").mockImplementation(
    (query) =>
      ({
        get matches() {
          return query.includes("767px") ? mobile : desktop;
        },
        media: query,
        onchange: null,
        addEventListener: (_type: string, listener: (event: MediaQueryListEvent) => void) => {
          listeners.add(listener);
        },
        removeEventListener: (_type: string, listener: (event: MediaQueryListEvent) => void) => {
          listeners.delete(listener);
        },
        addListener: vi.fn(),
        removeListener: vi.fn(),
        dispatchEvent: vi.fn(),
      }) as unknown as MediaQueryList,
  );

  return {
    setMode(nextMode: TestLayoutMode) {
      mobile = nextMode === "mobile";
      desktop = nextMode === "desktop";
      act(() => {
        listeners.forEach((listener) =>
          listener({ matches: mobile || desktop } as MediaQueryListEvent),
        );
      });
    },
  };
}

const renderShell = () =>
  render(
    <AppShell
      sidebar={
        <nav aria-label="Test workspace">
          <a href="#conversation" onClick={(event) => event.preventDefault()}>
            Kyoto itinerary
          </a>
        </nav>
      }
    >
      <p>Conversation content</p>
    </AppShell>,
  );

describe("AppShell navigation", () => {
  beforeEach(() => {
    useResponsiveNavigationStore.setState({
      layoutMode: "desktop",
      isOpen: false,
      isSidebarCollapsed: false,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("keeps the sidebar persistent on desktop", () => {
    installMatchMedia("desktop");
    renderShell();

    expect(
      screen.getByRole("complementary", { name: "Workspace" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Open navigation" }),
    ).not.toBeInTheDocument();
  });

  it("keeps a rail visible on compact desktop and tablet sizes", () => {
    installMatchMedia("compact");
    renderShell();

    expect(
      screen.getByRole("complementary", { name: "Workspace" }),
    ).toBeInTheDocument();
    expect(
      document.querySelector('[data-navigation="rail"]'),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Open navigation" }),
    ).not.toBeInTheDocument();
  });

  it("opens mobile navigation as a modal dialog", async () => {
    installMatchMedia("mobile");
    const user = userEvent.setup();
    renderShell();

    expect(
      screen.queryByRole("dialog", { name: "Workspace navigation" }),
    ).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Open navigation" }));

    const drawer = screen.getByRole("dialog", {
      name: "Workspace navigation",
    });
    expect(drawer).toHaveAttribute("open");
    expect(
      within(drawer).queryByRole("button", { name: "Close navigation" }),
    ).not.toBeInTheDocument();
  });

  it("closes after following a navigation link", async () => {
    installMatchMedia("mobile");
    const user = userEvent.setup();
    renderShell();

    await user.click(screen.getByRole("button", { name: "Open navigation" }));
    const drawer = screen.getByRole("dialog", {
      name: "Workspace navigation",
    });
    await user.click(
      within(drawer).getByRole("link", { name: "Kyoto itinerary" }),
    );

    await waitFor(() => {
      expect(
        screen.queryByRole("dialog", { name: "Workspace navigation" }),
      ).not.toBeInTheDocument();
    });
  });

  it("closes when the backdrop is clicked", async () => {
    installMatchMedia("mobile");
    const user = userEvent.setup();
    renderShell();

    await user.click(screen.getByRole("button", { name: "Open navigation" }));
    const drawer = screen.getByRole("dialog", {
      name: "Workspace navigation",
    });
    fireEvent.click(drawer);

    await waitFor(() => {
      expect(
        screen.queryByRole("dialog", { name: "Workspace navigation" }),
      ).not.toBeInTheDocument();
    });
  });

  it("closes on Escape and when resized to desktop", async () => {
    const media = installMatchMedia("mobile");
    const user = userEvent.setup();
    renderShell();

    await user.click(screen.getByRole("button", { name: "Open navigation" }));
    const drawer = screen.getByRole("dialog", {
      name: "Workspace navigation",
    });

    fireEvent(
      drawer,
      new Event("cancel", { bubbles: true, cancelable: true }),
    );

    await waitFor(() => {
      expect(
        screen.queryByRole("dialog", { name: "Workspace navigation" }),
      ).not.toBeInTheDocument();
    });

    await user.click(screen.getByRole("button", { name: "Open navigation" }));
    media.setMode("desktop");

    expect(
      screen.getByRole("complementary", { name: "Workspace" }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("button", { name: "Open navigation" }),
    ).not.toBeInTheDocument();
  });
});
