import type { RunAgentInput } from "@ag-ui/client";
import type { ResumeEntry } from "@ag-ui/core";
import { getJson, postJson } from "@/shared/api/client";
import {
  cancelRunResponseSchema,
  conversationListResponseSchema,
  conversationMessagesResponse,
  conversationResponseSchema,
  sendMessageResponse,
} from "./schemas";
import {
  type ConversationCreateRequest,
  type CancelRunResponse,
  type ConversationCreateResponse,
  type ConversationListResponse,
  type ConversationMessagesRequest,
  type ConversationMessagesResponse,
  type MessageSendRequest,
  type MessageSendResponse,
  type StreamMessageOptions,
} from "./types";
import { createAgentClient, runAgent } from "./agent-client";

//获取历史列表
export const getConversationList = async (): Promise<ConversationListResponse> =>
  getJson("/api/v1/conversations", conversationListResponseSchema);

//获取指定对话的messages 记录
export const getConversationMessageList = async (
  conversationId: string,
  { limit, cursor }: ConversationMessagesRequest = {},
): Promise<ConversationMessagesResponse> => {
  const params = new URLSearchParams();
  if (limit !== undefined) params.set("limit", String(limit));
  if (cursor !== undefined) params.set("cursor", cursor);
  const query = params.size > 0 ? `?${params.toString()}` : "";

  return getJson(
    `/api/v1/conversations/${conversationId}/messages${query}`,
    conversationMessagesResponse,
  );
};

//创建会话
export const createConversation = async (
  payload: ConversationCreateRequest,
  options?: { signal?: AbortSignal },
): Promise<ConversationCreateResponse> =>
  postJson("/api/v1/conversations", payload, conversationResponseSchema, options);

//发送单条消息
export const sendMessage = async (
  payload: MessageSendRequest,
  conversationId: string,
): Promise<MessageSendResponse> =>
  postJson(`/api/v1/conversations/${conversationId}/messages`, payload, sendMessageResponse);

export const cancelConversationRun = async (
  conversationId: string,
  runId: string,
  options?: { signal?: AbortSignal },
): Promise<CancelRunResponse> =>
  postJson(
    `/api/v1/conversations/${conversationId}/runs/${runId}/cancel`,
    {},
    cancelRunResponseSchema,
    options,
  );

export type ConversationStreamRequest =
  | {
      kind: "message";
      content: string;
    }
  | {
      kind: "resume";
      entry: ResumeEntry;
    };

export function streamMessage(
  payload: ConversationStreamRequest,
  conversationId: string,
  options?: StreamMessageOptions,
): ReturnType<typeof runAgent> {
  const agent = createAgentClient(`/api/v1/conversations/${conversationId}/messages/stream`);

  const input: RunAgentInput =
    payload.kind === "message"
      ? {
          threadId: conversationId,
          runId: crypto.randomUUID(),
          messages: [
            {
              id: crypto.randomUUID(),
              role: "user",
              content: payload.content,
            },
          ],
          tools: [],
          context: [],
          state: {},
          forwardedProps: {},
        }
      : {
          threadId: conversationId,
          runId: crypto.randomUUID(),
          messages: [],
          tools: [],
          context: [],
          state: {},
          forwardedProps: {},
          resume: [payload.entry],
        };

  return runAgent(agent, input, options?.signal);
}
