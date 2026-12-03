import { Outlet, useParams, useSearchParams } from "react-router";
import { useEffect } from "react";

import { useAuth, useAuthActions } from "@/components/auth/AuthContext";
import { useConversationList } from "@/data-provider/Conversations";
import { useModal } from "@/components/common/Modal/ModalContext";
import type { AccountMenuItem } from "./Sidebar/AccountMenu";
import { AppShell } from "./AppShell";
import { Content } from "./Content";
import { navigation } from "./Sidebar/navigation";
import { Sidebar, type RecentChatsState } from "./Sidebar";
import { ApiError } from "@/shared/api/client";
import type { AppOutletContext } from "@/routes/outletContext";

export const AppLayout = () => {
  const auth = useAuth();
  const { expireSession, logout } = useAuthActions();
  const {
    actions: { open: openModal },
  } = useModal();
  const [searchParams] = useSearchParams();
  const { conversationId: routeConversationId } = useParams();
  const currentUserId =
    auth.status === "authenticated" ? auth.user.id : null;
  const {
    data: conversations,
    error: conversationListError,
  } = useConversationList(currentUserId);

  const activeChatId = routeConversationId ?? null;
  const activeChatTitle =
    routeConversationId === undefined
      ? "New chat"
      : conversations?.find(
          (conversation) => conversation.id === routeConversationId,
        )?.title ?? "Chat";
  const activeNavigationId =
    routeConversationId === undefined
      ? "new chat"
      : searchParams.get("section") ?? "trip-planner";

  const isAuthenticated = auth.status === "authenticated";
  const displayName = auth.status === "authenticated" ? auth.user.displayName : "Guest";
  const detail = auth.status === "authenticated" ? auth.user.email : "Sign in to sync trips";
  const initials = displayName.slice(0, 1).toUpperCase();
  let recentChats: RecentChatsState;

  if (auth.status === "checking") {
    recentChats = { status: "loading" };
  } else if (auth.status === "error") {
    recentChats = { status: "error" };
  } else if (!isAuthenticated) {
    recentChats = {
      status: "ready",
      chats: [],
      emptyMessage: "Sign in to keep and revisit conversations.",
    };
  } else if (conversationListError) {
    recentChats = { status: "error" };
  } else if (conversations === undefined) {
    recentChats = { status: "loading" };
  } else {
    recentChats = {
      status: "ready",
      emptyMessage: "Start a new chat to see it here.",
      chats: conversations.map((conversation) => ({
        id: conversation.id,
        label: conversation.title,
        href: `/chat/${encodeURIComponent(conversation.id)}`,
      })),
    };
  }

  const openAuthModal = () => {
    openModal({ type: "auth" });
  };

  useEffect(() => {
    if (
      !(
        conversationListError instanceof ApiError &&
        conversationListError.status === 401
      )
    ) {
      return;
    }

    void expireSession();
    openModal({ type: "auth" });
  }, [conversationListError, expireSession, openModal]);

  const accountMenuItems: readonly AccountMenuItem[] = isAuthenticated
    ? [
        {
          id: "sign-out",
          label: "Sign out",
          onSelect: logout,
        },
      ]
    : [
        {
          id: "sign-in",
          label: "Sign in",
          onSelect: openAuthModal,
        },
      ];

  return (
    <AppShell
      sidebar={
        <Sidebar
          navigation={navigation}
          activeNavigationId={activeNavigationId}
          recentChats={recentChats}
          activeChatId={activeChatId}
          account={{ name: displayName, detail, initials }}
          accountMenuItems={accountMenuItems}
        />
      }
    >
      <Content>
        <Outlet
          context={
            {
              chatTitle: activeChatTitle,
            } satisfies AppOutletContext
          }
        />
      </Content>
    </AppShell>
  );
};
