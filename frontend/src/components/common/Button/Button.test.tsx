import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";

import composeIconUrl from "../../../../assets/icons/compose.svg?url";
import sidebarToggleUrl from "../../../../assets/icons/sidebar-toggle.svg?url";
import { Button } from "./Button";
import { ButtonLink } from "./ButtonLink";

describe("Button", () => {
  it("renders text, icon, and size variant together", () => {
    render(
      <Button
        variant="primary"
        size="lg"
        iconSrc={composeIconUrl}
      >
        New Chat
      </Button>,
    );

    const button = screen.getByRole("button", { name: "New Chat" });
    expect(button).not.toHaveAttribute("data-icon-only");
    expect(button).toHaveTextContent("New Chat");
  });

  it("renders an icon-only control with an accessible name", () => {
    render(
      <Button
        variant="ghost"
        size="icon-lg"
        iconSrc={sidebarToggleUrl}
        aria-label="Expand sidebar"
      />,
    );

    expect(
      screen.getByRole("button", { name: "Expand sidebar" }),
    ).toHaveAttribute("data-icon-only", "true");
  });

  it("keeps disabled state semantic", () => {
    render(
      <Button disabled iconSrc={composeIconUrl} size="md">
        Disabled action
      </Button>,
    );

    expect(
      screen.getByRole("button", { name: "Disabled action" }),
    ).toBeDisabled();
  });

  it("uses the same visual contract for navigation links", () => {
    render(
      <MemoryRouter>
        <ButtonLink
          to="/chat"
          variant="ghost"
          size="lg"
          iconSrc={composeIconUrl}
          state="selected"
          aria-current="page"
        >
          New Chat
        </ButtonLink>
      </MemoryRouter>,
    );

    const link = screen.getByRole("link", { name: "New Chat" });
    expect(link).toHaveAttribute("href", "/chat");
    expect(link).toHaveAttribute("data-active", "true");
    expect(link).toHaveAttribute("aria-current", "page");
  });
});
