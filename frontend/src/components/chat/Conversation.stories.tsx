import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { expect, waitFor, within } from "storybook/test";

import { Conversation } from "./Conversation";
import type { ChatMessage } from "./types";

const meta = {
  title: "Chat/Conversation",
  component: Conversation,
  parameters: {
    layout: "centered",
  },
  decorators: [
    (Story) => (
      <div
        style={{
          display: "flex",
          width: 720,
          height: 420,
          minHeight: 0,
          overflow: "hidden",
        }}
      >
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

const makeLongHistory = (count: number) =>
  Array.from({ length: count }, (_, index) => ({
    id: `long-history-${index + 1}`,
    role: index % 2 === 0 ? ("user" as const) : ("assistant" as const),
    content:
      index % 2 === 0
        ? `Plan stop ${Math.floor(index / 2) + 1}.`
        : `Recommendation for stop ${Math.floor(index / 2) + 1}.`,
  }));

const ScrollAnchorHarness = () => {
  const [messages, setMessages] = useState<ChatMessage[]>(() =>
    Array.from({ length: 60 }, (_, index) => ({
      id: `current-${index + 1}`,
      role: index % 2 === 0 ? ("user" as const) : ("assistant" as const),
      content: `Initial message ${index + 1}`,
    })),
  );

  return (
    <div style={{ display: "flex", height: 420 }}>
      <Conversation
        auth={{ status: "anonymous" }}
        messages={messages}
        olderMessages={{
          status: "ready",
          load: () => {
            setMessages((current) => [
              ...Array.from({ length: 20 }, (_, index) => ({
                id: `older-${index + 1}`,
                role:
                  index % 2 === 0
                    ? ("user" as const)
                    : ("assistant" as const),
                content: `Older message ${index + 1}`,
              })),
              ...current,
            ]);
          },
        }}
      />
    </div>
  );
};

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

export const LongHistory500: Story = {
  args: {
    messages: makeLongHistory(500),
  },
};

export const StressHistory1000: Story = {
  args: {
    messages: makeLongHistory(1000),
  },
};

export const ManualScrollAnchoring: Story = {
  args: {
    messages: makeLongHistory(40),
    olderMessages: {
      status: "ready",
      load: async () => {},
    },
  },
  play: async ({ canvasElement }) => {
    const conversation = canvasElement.querySelector("section");

    await waitFor(() => {
      expect(conversation).not.toBeNull();
      expect(getComputedStyle(conversation as Element).overflowAnchor).toBe("none");
    });
  },
};

export const PreservesVisibleMessageWhenLoadingOlder: Story = {
  render: () => <ScrollAnchorHarness />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    const conversation = canvasElement.querySelector("section") as HTMLElement;

    await waitFor(() => {
      expect(conversation.scrollHeight).toBeGreaterThan(conversation.clientHeight);
    });

    conversation.scrollTop = 50;
    conversation.dispatchEvent(new Event("scroll"));

    const visibleMessage = Array.from(
      conversation.querySelectorAll("article"),
    ).find((message) => {
      const rect = message.getBoundingClientRect();
      return (
        rect.bottom > conversation.getBoundingClientRect().top &&
        rect.top < conversation.getBoundingClientRect().bottom
      );
    });

    expect(visibleMessage).toBeDefined();
    const initialTop = visibleMessage!.getBoundingClientRect().top;
    const initialScrollTop = conversation.scrollTop;
    const initialScrollHeight = conversation.scrollHeight;

    await waitFor(() => {
      expect(canvas.getByText("Older message 1")).toBeInTheDocument();
    });

    await waitFor(() => {
      expect(
        Math.abs(visibleMessage!.getBoundingClientRect().top - initialTop),
      ).toBeLessThan(1);
      expect(conversation.scrollTop).toBeCloseTo(
        initialScrollTop +
          (conversation.scrollHeight - initialScrollHeight),
        0,
      );
    });
  },
};
