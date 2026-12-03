import z from "zod";

export const conversationCreateRequestSchema = z.object({
  message: z.string(),
});

export const conversationsRequestSchema = z.object({
  limit: z.int().optional(),
  offset: z.int().optional(),
});

export const conversationResponseSchema = z
  .object({
    id: z.string(),
    title: z.string(),
    created_at: z.string(),
    updated_at: z.string(),
  })
  .transform(({ created_at, updated_at, ...reset }) => ({
    ...reset,
    createdAt: created_at,
    updatedAt: updated_at,
  }));

export const conversationListResponseSchema = z.array(conversationResponseSchema);

export const sendMessageRequest = z.object({
  content: z.string().min(1),
});

const sendMessageResponseMessage = z.object({
  role: z.literal("assistant"),
  content: z.string(),
});

export const sendMessageResponse = z
  .object({
    run_id: z.string(),
    message: sendMessageResponseMessage,
  })
  .transform(({ run_id, ...rest }) => ({
    ...rest,
    runId: run_id,
  }));

const conversationMessageWireSchema = z.object({
  id: z.string(),
  conversation_id: z.string(),
  role: z.union([z.literal("assistant"), z.literal("user")]),
  content: z.string(),
  created_at: z.string(),
});

export const conversationMessageResponseSchema = conversationMessageWireSchema
  .transform(({ conversation_id, created_at, ...reset }) => ({
    ...reset,
    conversationId: conversation_id,
    createdAt: created_at,
  }));

export const conversationMessagesResponse = z
  .object({
    items: z.array(conversationMessageResponseSchema),
    has_more: z.boolean(),
    next_cursor: z.string().nullable(),
  })
  .superRefine(({ has_more, next_cursor }, context) => {
    if (has_more !== (next_cursor !== null)) {
      context.addIssue({
        code: "custom",
        path: ["next_cursor"],
        message: "next_cursor must be present exactly when has_more is true",
      });
    }
  })
  .transform(({ has_more, next_cursor, ...rest }) => ({
    ...rest,
    hasMore: has_more,
    nextCursor: next_cursor,
  }));

export const conversationMessagesRequestSchema = z.object({
  limit: z.int().optional(),
  cursor: z.string().min(1).optional(),
});

export const streamRunStartedSchema = z.object({
  runId: z.string(),
  conversationId: z.string(),
});

export const streamTextDeltaSchema = z.object({
  runId: z.string(),
  delta: z.string(),
});

export const streamRunCompletedSchema = z.object({
  runId: z.string(),
  userMessage: conversationMessageWireSchema
    .extend({ role: z.literal("user") })
    .transform(({ conversation_id, created_at, ...rest }) => ({
      ...rest,
      conversationId: conversation_id,
      createdAt: created_at,
    })),
  assistantMessage: conversationMessageWireSchema
    .extend({ role: z.literal("assistant") })
    .transform(({ conversation_id, created_at, ...rest }) => ({
      ...rest,
      conversationId: conversation_id,
      createdAt: created_at,
    })),
});

export const streamRunFailedSchema = z.object({
  runId: z.string().nullable(),
  code: z.string(),
  message: z.string(),
});

const streamToolEventBase = z.object({
  runId: z.string(),
  step: z.int().nonnegative(),
  callId: z.string(),
  toolName: z.string(),
});

export const streamToolStartedSchema = streamToolEventBase;

export const streamToolCompletedSchema = streamToolEventBase.extend({
  status: z.union([z.literal("success"), z.literal("error")]),
  errorCode: z.string().nullable(),
  durationMs: z.int().nonnegative(),
});

export const streamToolFailedSchema = streamToolEventBase.extend({
  phase: z.union([z.literal("validation"), z.literal("execution")]),
  errorCode: z.string(),
  durationMs: z.int().nonnegative(),
});
