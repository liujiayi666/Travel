import { useId, useState } from "react";
import { Link } from "react-router";
import {
  Flyout,
  FlyoutEmpty,
  FlyoutHeader,
  FlyoutItem,
  FlyoutList,
} from "@/components/common/Flyout";
import messageUrl from "../../../../../assets/icons/message.svg?url";
import type { RecentChatsState } from "./Sidebar.types";

interface RecentChatsFlyoutProps {
  recentChats: RecentChatsState;
  activeChatId: string | null;
}

export const RecentChatsFlyout = ({
  recentChats,
  activeChatId,
}: RecentChatsFlyoutProps) => {
  const [open, setOpen] = useState(false);
  const flyoutId = useId();
  const chats = recentChats.status === "ready" ? recentChats.chats : [];
  const hasActiveChat = chats.some((chat) => chat.id === activeChatId);

  return (
    <Flyout
      id={flyoutId}
      open={open}
      onOpenChange={setOpen}
      triggerIconSrc={messageUrl}
      triggerLabel="Recent chats"
      triggerState={hasActiveChat ? "selected" : "default"}
      placement="right"
      ariaLabel="Recent chats"
      size="md"
      padding="sm"
    >
      <FlyoutHeader>Recent chats</FlyoutHeader>
      {recentChats.status === "loading" ? (
        <FlyoutEmpty role="status">Loading recent chats…</FlyoutEmpty>
      ) : recentChats.status === "error" ? (
        <FlyoutEmpty tone="danger" role="alert">
          Could not load recent chats.
        </FlyoutEmpty>
      ) : recentChats.chats.length === 0 ? (
        <FlyoutEmpty>{recentChats.emptyMessage}</FlyoutEmpty>
      ) : (
        <FlyoutList ariaLabel="Recent conversations">
          {recentChats.chats.map((chat) => (
            <FlyoutItem
              key={chat.id}
              state={chat.id === activeChatId ? "selected" : "default"}
            >
              <Link
                to={chat.href}
                aria-current={
                  chat.id === activeChatId ? "page" : undefined
                }
                onClick={() => setOpen(false)}
              >
                {chat.label}
              </Link>
            </FlyoutItem>
          ))}
        </FlyoutList>
      )}
    </Flyout>
  );
};
