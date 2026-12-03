import { useState } from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import messageIconUrl from "../../../../assets/icons/message.svg?url";
import { Flyout } from "./Flyout";

const FlyoutHarness = () => {
  const [open, setOpen] = useState(false);

  return (
    <Flyout
      id="recent-chats"
      open={open}
      onOpenChange={setOpen}
      triggerIconSrc={messageIconUrl}
      triggerLabel="Open recent chats"
      placement="right"
      ariaLabel="Recent chats"
    >
      <a href="#conversation">Kyoto itinerary</a>
    </Flyout>
  );
};

describe("Flyout", () => {
  it("dismisses when the pointer moves outside the anchor and content", async () => {
    const user = userEvent.setup();
    render(<FlyoutHarness />);

    await user.click(
      screen.getByRole("button", { name: "Open recent chats" }),
    );
    expect(
      screen.getByRole("dialog", { name: "Recent chats" }),
    ).toBeInTheDocument();

    fireEvent.pointerDown(document.body);

    expect(
      screen.queryByRole("dialog", { name: "Recent chats" }),
    ).not.toBeInTheDocument();
  });

  it("dismisses on Escape and returns focus to the anchor", async () => {
    const user = userEvent.setup();
    render(<FlyoutHarness />);
    const trigger = screen.getByRole("button", {
      name: "Open recent chats",
    });

    await user.click(trigger);
    await user.keyboard("{Escape}");

    expect(
      screen.queryByRole("dialog", { name: "Recent chats" }),
    ).not.toBeInTheDocument();
    expect(trigger).toHaveFocus();
  });
});
