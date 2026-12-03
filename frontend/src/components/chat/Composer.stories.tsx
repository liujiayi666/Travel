import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, waitFor, within } from "storybook/test";

import { Composer } from "./Composer";

const meta = {
  title: "Chat/Composer",
  component: Composer,
  parameters: {
    layout: "centered",
  },
  decorators: [
    (Story) => (
      <div style={{ width: 720 }}>
        <Story />
      </div>
    ),
  ],
  args: {
    state: {
      draft: "Plan a quiet five-day trip to Kyoto.",
      phase: "ready",
      canStop: false,
    },
    actions: {
      changeDraft: fn(),
      submit: fn(),
      stop: fn(),
    },
  },
} satisfies Meta<typeof Composer>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Ready: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);

    await waitFor(() => {
      const composer = canvasElement.querySelector("form");
      const send = canvas.getByRole("button", { name: "Start planning" });

      expect(composer).not.toBeNull();

      const composerRect = composer?.getBoundingClientRect();
      const sendRect = send.getBoundingClientRect();
      const composerCenter =
        (composerRect?.top ?? 0) + (composerRect?.height ?? 0) / 2;
      const sendCenter = sendRect.top + sendRect.height / 2;
      const bottomInset =
        (composerRect?.bottom ?? 0) - sendRect.bottom;

      expect(Math.abs(composerCenter - sendCenter)).toBeLessThan(1);
      expect(bottomInset).toBeGreaterThanOrEqual(7);
      expect(bottomInset).toBeLessThanOrEqual(10);
    });
  },
};

export const MultiLineDraft: Story = {
  args: {
    state: {
      draft: [
        "杭州三天两晚可以这样安排：",
        "第一天下午沿西湖散步。",
        "第二天下雨时优先安排博物馆。",
        "第三天不要安排得太早。",
      ].join("\n"),
      phase: "ready",
      canStop: false,
    },
  },
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);

    await waitFor(() => {
      const composer = canvasElement.querySelector("form");
      const textarea = canvas.getByRole("textbox", {
        name: "Describe your trip",
      });
      const send = canvas.getByRole("button", { name: "Start planning" });

      expect(composer).not.toBeNull();

      const composerRect = composer?.getBoundingClientRect();
      const sendRect = send.getBoundingClientRect();
      const textareaRect = textarea.getBoundingClientRect();
      const bottomInset =
        (composerRect?.bottom ?? 0) - sendRect.bottom;

      expect(bottomInset).toBeGreaterThanOrEqual(7);
      expect(bottomInset).toBeLessThanOrEqual(10);
      expect(getComputedStyle(textarea).paddingBottom).toBe("8px");
      expect(sendRect.top).toBeGreaterThanOrEqual(
        textareaRect.bottom - 1,
      );
    });
  },
};

export const LongDraft: Story = {
  args: {
    state: {
      draft: Array.from(
        { length: 28 },
        (_, index) =>
          `Day ${index + 1}: keep the pace relaxed and leave time for local food.`,
      ).join("\n"),
      phase: "ready",
      canStop: false,
    },
  },
};

export const CheckingSession: Story = {
  args: {
    state: {
      draft: "",
      phase: "checking",
      canStop: false,
    },
  },
};

export const Sending: Story = {
  args: {
    state: {
      draft: "",
      phase: "sending",
      canStop: true,
    },
  },
};

export const SessionError: Story = {
  args: {
    state: {
      draft: "Plan a quiet five-day trip to Kyoto.",
      phase: "error",
      canStop: false,
    },
  },
};
