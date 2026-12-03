import { beforeEach, describe, expect, it } from "vitest";

import { useResponsiveNavigationStore } from "./responsiveNavigationStore";

describe("responsive navigation layout state", () => {
  beforeEach(() => {
    useResponsiveNavigationStore.setState({
      layoutMode: "desktop",
      isOpen: false,
      isSidebarCollapsed: false,
    });
  });

  it("auto-collapses when entering compact width", () => {
    useResponsiveNavigationStore.getState().setLayoutMode("compact");

    expect(
      useResponsiveNavigationStore.getState().isSidebarCollapsed,
    ).toBe(true);
  });

  it("auto-expands when entering desktop width", () => {
    useResponsiveNavigationStore.setState({
      layoutMode: "compact",
      isSidebarCollapsed: true,
    });

    useResponsiveNavigationStore.getState().setLayoutMode("desktop");

    expect(
      useResponsiveNavigationStore.getState().isSidebarCollapsed,
    ).toBe(false);
  });

  it("allows compact layout to expand without changing its breakpoint", () => {
    useResponsiveNavigationStore.setState({
      layoutMode: "compact",
      isSidebarCollapsed: true,
    });

    useResponsiveNavigationStore.getState().toggleSidebar();

    expect(
      useResponsiveNavigationStore.getState().isSidebarCollapsed,
    ).toBe(false);
    expect(useResponsiveNavigationStore.getState().layoutMode).toBe(
      "compact",
    );
  });
});
