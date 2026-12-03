import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it } from "vitest";

import { useResponsiveNavigationStore } from "@/store/layout";
import { MobileNavigationToggle } from "./MobileNavigationToggle";

describe("MobileNavigationToggle", () => {
  beforeEach(() => {
    useResponsiveNavigationStore.setState({
      layoutMode: "mobile",
      isOpen: false,
      isSidebarCollapsed: true,
    });
  });

  it("opens mobile navigation", async () => {
    const user = userEvent.setup();

    render(<MobileNavigationToggle />);

    await user.click(
      screen.getByRole("button", { name: "Open navigation" }),
    );

    expect(useResponsiveNavigationStore.getState().isOpen).toBe(true);
  });

  it("stays hidden outside mobile layout", () => {
    useResponsiveNavigationStore.setState({
      layoutMode: "desktop",
      isSidebarCollapsed: false,
    });

    render(<MobileNavigationToggle />);

    expect(
      screen.queryByRole("button", { name: "Open navigation" }),
    ).not.toBeInTheDocument();
  });
});
