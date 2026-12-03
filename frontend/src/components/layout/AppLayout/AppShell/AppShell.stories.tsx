import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, within } from "storybook/test";

import { AppShell } from "./AppShell";

const ShellSidebar = () => (
  <nav
    aria-label="Storybook workspace"
    style={{ display: "grid", gap: 8 }}
  >
    <strong>Travel Copilot</strong>
    <a href="#new-chat">New Chat</a>
    <a href="#hangzhou">杭州三日行程</a>
  </nav>
);

const meta = {
  title: "Layout/AppShell",
  component: AppShell,
  parameters: {
    layout: "fullscreen",
  },
  args: {
    sidebar: <ShellSidebar />,
    children: (
      <div style={{ padding: 32 }}>
        <h1>杭州三日行程</h1>
        <p>Conversation content</p>
      </div>
    ),
  },
} satisfies Meta<typeof AppShell>;

export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);

    expect(
      canvas.getByRole("main"),
    ).toHaveTextContent("Conversation content");
    expect(
      canvas.getByRole("link", { name: "New Chat" }),
    ).toBeInTheDocument();
  },
};
