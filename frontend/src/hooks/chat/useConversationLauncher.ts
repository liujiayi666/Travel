import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";

import {
  conversationKeys,
  useCreateConversationMutation,
  type ConversationCreateResponse,
} from "@/data-provider/Conversations";

export interface UseConversationLauncherOptions {
  userId: string | null;
}

export interface UseConversationLauncherResult {
  createConversation: (input: {
    content: string;
    signal?: AbortSignal;
  }) => Promise<ConversationCreateResponse>;
  navigateToConversation: (conversationId: string) => void;
}

export const useConversationLauncher = ({
  userId,
}: UseConversationLauncherOptions): UseConversationLauncherResult => {
  const queryClient = useQueryClient();
  const navigate = useNavigate();
  const createMutation = useCreateConversationMutation();

  const createConversation = async ({
    content,
    signal,
  }: {
    content: string;
    signal?: AbortSignal;
  }) => {
    const conversation = await createMutation.mutateAsync({
      payload: { message: content },
      signal,
    });
    void queryClient.invalidateQueries({
      queryKey: conversationKeys.lists(userId ?? "anonymous"),
    });
    return conversation;
  };

  return {
    createConversation,
    navigateToConversation: (conversationId) => {
      navigate(`/chat/${conversationId}`, { replace: true });
    },
  };
};
