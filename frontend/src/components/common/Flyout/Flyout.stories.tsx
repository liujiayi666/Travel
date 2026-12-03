import { useState } from "react";
import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, userEvent, waitFor, within } from "storybook/test";

import messageIconUrl from "../../../../assets/icons/message.svg?url";
import { Flyout } from "./Flyout";
import { FlyoutHeader } from "./FlyoutHeader";
import { FlyoutItem } from "./FlyoutItem";
import { FlyoutList } from "./FlyoutList";

const FlyoutHarness = () => {
  const [open, setOpen] = useState(false);

  return (
    <Flyout
      id="storybook-recent-chats"
      open={open}
      onOpenChange={setOpen}
      triggerIconSrc={messageIconUrl}
      triggerLabel="Open recent chats"
      placement="bottom"
      ariaLabel="Recent chats"
      size="md"
    >
      <FlyoutHeader>Recent chats</FlyoutHeader>
      <FlyoutList ariaLabel="Recent conversations">
        <FlyoutItem state="selected">
          <a href="#hangzhou">杭州三日行程</a>
        </FlyoutItem>
        <FlyoutItem>
          <a href="#tokyo">东京预算规划</a>
        </FlyoutItem>
      </FlyoutList>
    </Flyout>
  );
};

const meta = {
  title: "UI/Flyout",
  component: FlyoutHarness,
  parameters: {
    layout: "centered",
  },
} satisfies Meta<typeof FlyoutHarness>;

export default meta;
type Story = StoryObj<typeof meta>;

export const RecentChats: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);

    await userEvent.click(
      canvas.getByRole("button", { name: "Open recent chats" }),
    );

    await waitFor(() =>
      expect(
        within(document.body).getByRole("dialog", {
          name: "Recent chats",
        }),
      ).toBeVisible(),
    );
  },
};
