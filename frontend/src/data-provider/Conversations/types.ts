import type z from "zod";
import type {
  conversationCreateRequestSchema,
  conversationListResponseSchema,
  conversationMessageResponseSchema,
  conversationMessagesRequestSchema,
  conversationMessagesResponse,
  conversationResponseSchema,
  conversationsRequestSchema,
  sendMessageRequest,
  sendMessageResponse,
  streamRunCompletedSchema,
  streamRunFailedSchema,
  streamRunStartedSchema,
  streamTextDeltaSchema,
  streamToolCompletedSchema,
  streamToolFailedSchema,
  streamToolStartedSchema,
} from "./schemas";

export type ConversationCreateRequest = z.output<typeof conversationCreateRequestSchema>;
export type ConversationCreateResponse = z.output<typeof conversationResponseSchema>;
export type ConversationListRequest = z.output<typeof conversationsRequestSchema>;
export type ConversationListResponse = z.output<typeof conversationListResponseSchema>;
export type ConversationMessagesRequest = z.output<typeof conversationMessagesRequestSchema>;

export type MessageSendRequest = z.output<typeof sendMessageRequest>;
export type MessageSendResponse = z.output<typeof sendMessageResponse>;

//list
export type ConversationMessagesResponse = z.output<typeof conversationMessagesResponse>;

//sigle message
export type ConversationMessageResponse = z.output<typeof conversationMessageResponseSchema>;

export type StreamRunStartedPayload = z.output<typeof streamRunStartedSchema>;

export type StreamTextDeltaPayload = z.output<typeof streamTextDeltaSchema>;

export type StreamRunCompletedPayload = z.output<typeof streamRunCompletedSchema>;

export type StreamRunFailedPayload = z.output<typeof streamRunFailedSchema>;
export type StreamToolStartedPayload = z.output<typeof streamToolStartedSchema>;
export type StreamToolCompletedPayload = z.output<typeof streamToolCompletedSchema>;
export type StreamToolFailedPayload = z.output<typeof streamToolFailedSchema>;

export const MessageStreamEventType = {
  RunStarted: "run.started",
  TextDelta: "text.delta",
  ToolStarted: "tool.started",
  ToolCompleted: "tool.completed",
  ToolFailed: "tool.failed",
  RunCompleted: "run.completed",
  RunFailed: "run.failed",
} as const;

export type MessageSseType = (typeof MessageStreamEventType)[keyof typeof MessageStreamEventType];

export type MessageStreamEvent =
  | ({
      type: typeof MessageStreamEventType.RunStarted;
    } & StreamRunStartedPayload)
  | ({
      type: typeof MessageStreamEventType.TextDelta;
    } & StreamTextDeltaPayload)
  | ({
      type: typeof MessageStreamEventType.ToolStarted;
    } & StreamToolStartedPayload)
  | ({
      type: typeof MessageStreamEventType.ToolCompleted;
    } & StreamToolCompletedPayload)
  | ({
      type: typeof MessageStreamEventType.ToolFailed;
    } & StreamToolFailedPayload)
  | ({
      type: typeof MessageStreamEventType.RunCompleted;
    } & StreamRunCompletedPayload)
  | ({
      type: typeof MessageStreamEventType.RunFailed;
    } & StreamRunFailedPayload);

export interface StreamMessageOptions {
  signal?: AbortSignal;
  // onEvent: (event: MessageStreamEvent) => void;
}
