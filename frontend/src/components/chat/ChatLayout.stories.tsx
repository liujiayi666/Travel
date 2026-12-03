import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, waitFor, within } from "storybook/test";

import type { AuthState } from "@/components/auth";
import { ChatHeader } from "./ChatHeader";
import { ChatLayout, type ChatLayoutVariant } from "./ChatLayout";
import { Composer, type ComposerState } from "./Composer";
import { Conversation } from "./Conversation";
import type { ChatMessage } from "./types";

const composerActions = {
  changeDraft: fn(),
  submit: fn(),
  stop: fn(),
};

interface StoryFrameProps {
  variant: ChatLayoutVariant;
  title?: string;
  auth: AuthState;
  messages?: readonly ChatMessage[];
  showWelcome?: boolean;
  composerState?: ComposerState;
}

const StoryFrame = ({
  variant,
  title = "New chat",
  auth,
  messages = [],
  showWelcome = true,
  composerState = {
    draft: "",
    phase: "ready",
    canStop: false,
  },
}: StoryFrameProps) => (
  <ChatLayout
    variant={variant}
    header={<ChatHeader title={title} />}
  >
    <Conversation
      auth={auth}
      messages={messages}
      showWelcome={showWelcome}
    />
    <Composer state={composerState} actions={composerActions} />
  </ChatLayout>
);

const meta = {
  title: "Chat/ChatLayout",
  component: ChatLayout,
  parameters: {
    layout: "fullscreen",
  },
  args: {
    variant: "empty",
  },
} satisfies Meta<typeof ChatLayout>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Anonymous: Story = {
  args: {
    variant: "empty",
    children: null,
  },
  render: (args) => (
    <StoryFrame
      variant={args.variant}
      auth={{ status: "anonymous" }}
    />
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);

    await waitFor(() => {
      const welcomeRow = canvas
        .getByText(/Where are you thinking of going\?/)
        .closest<HTMLElement>('[data-role="assistant"]');
      const bubble = welcomeRow?.firstElementChild;
      const composer = canvasElement.querySelector("form");
      const composerArea = composer?.parentElement;

      expect(welcomeRow).not.toBeNull();
      expect(bubble).toBeInstanceOf(HTMLElement);
      expect(composer).not.toBeNull();
      expect(composerArea).not.toBeNull();

      const rowRect = welcomeRow?.getBoundingClientRect();
      const bubbleRect = bubble?.getBoundingClientRect();
      const composerRect = composer?.getBoundingClientRect();
      const rowCenter = (rowRect?.left ?? 0) + (rowRect?.width ?? 0) / 2;

      expect(
        Math.abs(
          rowCenter -
            ((bubbleRect?.left ?? 0) + (bubbleRect?.width ?? 0) / 2),
        ),
      ).toBeLessThan(1);
      expect(
        Math.abs(
          rowCenter -
            ((composerRect?.left ?? 0) + (composerRect?.width ?? 0) / 2),
        ),
      ).toBeLessThan(1);
      expect(
        getComputedStyle(
          composerArea as HTMLElement,
          "::before",
        ).display,
      ).toBe("none");

      const section = canvasElement.querySelector<HTMLElement>(
        '[data-chat-layout="empty"]',
      );
      const header = canvasElement.querySelector("header");

      expect(section).not.toBeNull();
      expect(header).not.toBeNull();
      expect(
        Math.abs(
          (header?.getBoundingClientRect().top ?? 0) -
            (section?.getBoundingClientRect().top ?? 0),
        ),
      ).toBeLessThan(1);
    });
  },
};

export const SignedIn: Story = {
  args: {
    variant: "empty",
    children: null,
  },
  render: (args) => (
    <StoryFrame
      variant={args.variant}
      auth={{
        status: "authenticated",
        user: {
          id: "user-1",
          displayName: "gaga",
          email: "gaga@outlook.com",
          createdAt: "2026-10-27T00:00:00Z",
        },
      }}
    />
  ),
};

export const SessionError: Story = {
  args: {
    variant: "empty",
    children: null,
  },
  render: (args) => (
    <StoryFrame
      variant={args.variant}
      auth={{
        status: "error",
        message: "Unable to restore your session.",
      }}
      composerState={{
        draft: "",
        phase: "error",
        canStop: false,
      }}
    />
  ),
};

export const WideLongConversation: Story = {
  args: {
    variant: "conversation",
    children: null,
  },
  render: (args) => (
    <StoryFrame
      variant={args.variant}
      title="杭州三日行程"
      auth={{
        status: "authenticated",
        user: {
          id: "user-1",
          displayName: "gaga",
          email: "gaga@outlook.com",
          createdAt: "2026-10-27T00:00:00Z",
        },
      }}
      messages={[
        {
          role: "user",
          content:
            "从上海出发，安排一个节奏舒缓的三天杭州行程，并考虑第二天下午下雨。",
        },
        {
          role: "assistant",
          content: [
            "## 杭州三日行程",
            "",
            "- 第一天：西湖与北山街",
            "- 第二天：灵隐寺与茶叶博物馆",
            "- 第三天：小河直街后返程",
            "",
            "> 第二天下雨时，把户外散步替换为浙江省博物馆。",
          ].join("\n"),
        },
      ]}
      showWelcome={false}
      composerState={{
        draft: "第三天希望下午三点前回到上海。",
        phase: "ready",
        canStop: false,
      }}
    />
  ),
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);

    await waitFor(() => {
      const messageRow = canvas.getByLabelText("Your message");
      const composer = canvasElement.querySelector("form");

      expect(messageRow).toBeInTheDocument();
      expect(composer).not.toBeNull();

      const rowRect = messageRow.getBoundingClientRect();
      const composerRect = composer?.getBoundingClientRect();
      const rowCenter = rowRect.left + rowRect.width / 2;
      const composerCenter =
        (composerRect?.left ?? 0) + (composerRect?.width ?? 0) / 2;

      expect(composerRect?.width ?? 0).toBeCloseTo(
        Math.min(900, rowRect.width),
        0,
      );
      expect(Math.abs(rowCenter - composerCenter)).toBeLessThan(1);

      const header = canvasElement.querySelector("header");
      expect(header).not.toBeNull();
      expect(getComputedStyle(header as HTMLElement).borderBottomWidth).toBe(
        "0px",
      );
      expect(getComputedStyle(header as HTMLElement).boxShadow).toBe("none");
      expect(
        within(header as HTMLElement).getByRole("heading", {
          level: 1,
          name: "杭州三日行程",
        }),
      ).toBeVisible();
    });
  },
};
