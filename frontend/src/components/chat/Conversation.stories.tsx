import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, waitFor, within } from "storybook/test";

import { Conversation } from "./Conversation";

const meta = {
  title: "Chat/Conversation",
  component: Conversation,
  parameters: {
    layout: "centered",
  },
  decorators: [
    (Story) => (
      <div style={{ width: 720, minHeight: 420 }}>
        <Story />
      </div>
    ),
  ],
  args: {
    auth: { status: "anonymous" },
  },
} satisfies Meta<typeof Conversation>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Empty: Story = {};

export const SignedIn: Story = {
  args: {
    auth: {
      status: "authenticated",
      user: {
        id: "user-1",
        displayName: "gaga",
        email: "gaga@outlook.com",
        createdAt: "2026-10-27T00:00:00Z",
      },
    },
  },
};

export const SessionError: Story = {
  args: {
    auth: {
      status: "error",
      message: "Unable to restore your session.",
    },
  },
};

export const Sending: Story = {
  args: {
    messages: [{ role: "user", content: "Plan a quiet trip to Kyoto." }],
    isSending: true,
  },
};

export const LongItinerary: Story = {
  args: {
    messages: [
      {
        role: "user",
        content:
          "我想从上海出发，三天两晚去杭州，不要太赶。第二天下午希望安排适合下雨的室内活动。",
      },
      {
        role: "assistant",
        content: [
          "## 杭州三日行程",
          "",
          "第一天上午从上海虹桥出发，抵达后先放下行李，再沿北山街慢慢散步。",
          "",
          "- 第一天：西湖、北山街",
          "- 第二天：灵隐寺、茶叶博物馆",
          "- 第三天：小河直街、返程",
          "",
          "> 雨天可以把第二天下午替换为浙江省博物馆。",
          "",
          "参考：https://example.com/travel-plan/with-a-very-long-unbroken-path-that-should-never-overflow-the-message-bubble",
        ].join("\n"),
      },
    ],
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);

    await waitFor(() => {
      const userRow = canvas.getByLabelText("Your message");
      const bubble = userRow.firstElementChild as HTMLElement;
      const rowWidth = userRow.getBoundingClientRect().width;
      const bubbleWidth = bubble.getBoundingClientRect().width;

      expect(rowWidth).toBeGreaterThan(0);
      expect(bubbleWidth).toBeLessThanOrEqual(rowWidth * 0.75 + 1);
    });
  },
};

export const SendError: Story = {
  args: {
    messages: [{ role: "user", content: "Plan a quiet trip to Kyoto." }],
    sendError: "Language model request timed out",
  },
};
