import { useAuth, useAuthActions } from "@/components/auth/AuthContext";
import { ChatSession } from "@/components/chat";
import { isConversationId } from "@/components/chat/chats";
import { useModal } from "@/components/common/Modal/ModalContext";
import { useOutletContext, useParams } from "react-router";
import type { AppOutletContext } from "./outletContext";

export const ChatRoute = () => {
  const auth = useAuth();
  const { expireSession } = useAuthActions();
  const { conversationId: routeConversationId } = useParams();
  const outletContext = useOutletContext<AppOutletContext | null>();
  const {
    actions: { open: openModal },
  } = useModal();

  const conversationId = routeConversationId ?? null;
  const invalidConversationId =
    routeConversationId !== undefined &&
    !isConversationId(routeConversationId);
  const currentUserId =
    auth.status === "authenticated" ? auth.user.id : null;
  const chatTitle =
    outletContext?.chatTitle ??
    (conversationId === null ? "New chat" : "Chat");

  const handleAuthRequired = async () => {
    if (auth.status === "authenticated") {
      await expireSession();
    }
    openModal({ type: "auth" });
  };

  return (
    <ChatSession
      key={`${currentUserId ?? "anonymous"}:${conversationId ?? "new"}`}
      conversationId={invalidConversationId ? null : conversationId}
      invalidConversationId={invalidConversationId}
      title={chatTitle}
      auth={auth}
      onAuthRequired={handleAuthRequired}
    />
  );
};
