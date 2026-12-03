import type { Meta, StoryObj } from "@storybook/react-vite";
import { expect, fn, userEvent, waitFor, within } from "storybook/test";
import { MemoryRouter } from "react-router";

import composeIconUrl from "../../../../../assets/icons/compose.svg?url";
import messageIconUrl from "../../../../../assets/icons/message.svg?url";
import { Sidebar } from "./Sidebar";

const meta = {
  title: "Layout/Sidebar",
  component: Sidebar,
  parameters: {
    layout: "fullscreen",
  },
  decorators: [
    (Story) => (
      <MemoryRouter>
        <div style={{ width: 260 }}>
          <Story />
        </div>
      </MemoryRouter>
    ),
  ],
  args: {
    navigation: [
      {
        id: "trip-planner",
        label: "Trip planner",
        iconSrc: composeIconUrl,
        href: "/?section=trip-planner",
      },
      {
        id: "my-trips",
        label: "My trips",
        iconSrc: messageIconUrl,
        href: "/?section=my-trips",
      },
      {
        id: "explore",
        label: "Explore places",
        iconSrc: messageIconUrl,
        href: "/?section=explore",
      },
      {
        id: "saved-guides",
        label: "Saved guides",
        iconSrc: messageIconUrl,
        href: "/?section=saved-guides",
      },
    ],
    activeNavigationId: "trip-planner",
    recentChats: {
      status: "ready",
      emptyMessage: "Start a new chat to see it here.",
      chats: [
        {
          id: "kyoto",
          label: "Kyoto in five days",
          href: "/chat/kyoto",
        },
        {
          id: "islands",
          label: "Bali or Phuket?",
          href: "/chat/islands",
        },
      ],
    },
    activeChatId: "kyoto",
    account: {
      name: "Jamie Lee",
      detail: "jamie@example.com",
      initials: "J",
    },
    accountMenuItems: [
      {
        id: "sign-out",
        label: "Sign out",
        onSelect: fn(),
      },
    ],
  },
} satisfies Meta<typeof Sidebar>;

export default meta;
type Story = StoryObj<typeof meta>;

export const SignedIn: Story = {};

export const EmptyRecentChats: Story = {
  args: {
    activeChatId: null,
    recentChats: {
      status: "ready",
      chats: [],
      emptyMessage: "Start a new chat to see it here.",
    },
  },
};

export const LoadingRecentChats: Story = {
  args: {
    recentChats: {
      status: "loading",
    },
  },
};

export const RecentChatsError: Story = {
  args: {
    recentChats: {
      status: "error",
    },
  },
};

export const AccountMenuOpen: Story = {
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.click(
      canvas.getByRole("button", { name: /account menu/i }),
    );
    await waitFor(() =>
      expect(canvas.getByRole("button", { name: "Sign out" })).toBeVisible(),
    );
  },
};

export const SignedOut: Story = {
  args: {
    account: {
      name: "Guest",
      detail: "Sign in to sync trips",
      initials: "G",
    },
    accountMenuItems: [
      {
        id: "sign-in",
        label: "Sign in",
        onSelect: fn(),
      },
    ],
  },
};
