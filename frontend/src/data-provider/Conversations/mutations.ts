import { useMutation } from "@tanstack/react-query";

import { createConversation, sendMessage } from "./requests";
import type { ConversationCreateRequest, MessageSendRequest } from "./types";

export const useCreateConversationMutation = () =>
  useMutation({
    mutationFn: ({
      payload,
      signal,
    }: {
      payload: ConversationCreateRequest;
      signal?: AbortSignal;
    }) => createConversation(payload, { signal }),
  });

export const useSendMessageMutation = () =>
  useMutation({
    mutationFn: ({
      conversationId,
      payload,
    }: {
      conversationId: string;
      payload: MessageSendRequest;
    }) => sendMessage(payload, conversationId),
  });
