import type { ChatSummary } from "@/components/chat/chats";
import type { AccountMenuItem } from "./AccountMenu";

export interface NavigationItem {
  id: string;
  label: string;
  iconSrc: string;
  href: string;
}

export type RecentChat = ChatSummary;

export type RecentChatsState =
  | { status: "loading" }
  | { status: "error" }
  | {
      status: "ready";
      chats: readonly RecentChat[];
      emptyMessage: string;
    };

export interface Account {
  name: string;
  detail: string;
  initials: string;
}

export interface SidebarContentProps {
  navigation: readonly NavigationItem[];
  activeNavigationId: string;
  recentChats: RecentChatsState;
  activeChatId: string | null;
  account: Account;
  accountMenuItems: readonly AccountMenuItem[];
}

export interface SidebarToggleAction {
  label: string;
  onToggle: () => void;
}
