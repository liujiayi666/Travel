import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { getConversationList, getConversationMessageList } from "./requests";
import { conversationKeys } from "./keys";
import { useSessionLifecycleStore } from "@/store/session";

const MESSAGE_PAGE_SIZE = 5;

export interface ConversationMessagesOptions {
  backgroundRefetch?: "enabled" | "paused";
}

export const useConversationList = (userId: string | null) => {
  const queriesEnabled = useSessionLifecycleStore((state) => state.queriesEnabled);

  return useQuery({
    queryKey: conversationKeys.lists(userId ?? "anonymous"),
    queryFn: () => getConversationList(),
    enabled: queriesEnabled && !!userId,
  });
};

export const useConversationMessages = (
  userId: string | null,
  conversationId: string | null,
  { backgroundRefetch = "enabled" }: ConversationMessagesOptions = {},
) => {
  const queriesEnabled = useSessionLifecycleStore((state) => state.queriesEnabled);
  const shouldRefetchInBackground = backgroundRefetch === "enabled";

  return useInfiniteQuery({
    queryKey: conversationKeys.messages(userId ?? "anonymous", conversationId ?? "new"),
    queryFn: ({ pageParam }) =>
      getConversationMessageList(conversationId!, {
        limit: MESSAGE_PAGE_SIZE,
        cursor: pageParam ?? undefined,
      }),
    initialPageParam: null as string | null,
    getNextPageParam: (lastPage) =>
      lastPage.hasMore ? lastPage.nextCursor : undefined,
    enabled: queriesEnabled && Boolean(userId && conversationId),
    refetchOnMount: shouldRefetchInBackground,
    refetchOnReconnect: shouldRefetchInBackground,
    refetchOnWindowFocus: shouldRefetchInBackground,
  });
};
