import type { Meta, StoryObj } from "@storybook/react-vite";
import { fn } from "storybook/test";

import { Button } from "@/components/common/Button";
import { ChatHeader } from "./ChatHeader";

const meta = {
  title: "Chat/ChatHeader",
  component: ChatHeader,
  parameters: {
    layout: "fullscreen",
  },
  args: {
    title: "杭州三日行程",
  },
} satisfies Meta<typeof ChatHeader>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};

export const WithSlots: Story = {
  args: {
    leadingAction: (
      <Button
        variant="ghost"
        size="md"
        onClick={fn()}
      >
        Back
      </Button>
    ),
    actions: (
      <Button
        variant="secondary"
        size="md"
        onClick={fn()}
      >
        Share
      </Button>
    ),
  },
};
