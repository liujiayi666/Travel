import z from "zod";

import { itineraryPreviewArtifactSchema } from "./previewSchemas";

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
  status: z.union([z.literal("completed"), z.literal("cancelled")]).default("completed"),
  artifact: itineraryPreviewArtifactSchema.nullable().optional(),
  created_at: z.string(),
});

export const conversationMessageResponseSchema = conversationMessageWireSchema.transform(
  ({ conversation_id, created_at, ...reset }) => ({
    ...reset,
    conversationId: conversation_id,
    createdAt: created_at,
  }),
);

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

export const cancelRunResponseSchema = z
  .object({
    run_id: z.string(),
    status: z.union([
      z.literal("cancel_requested"),
      z.literal("running"),
      z.literal("completed"),
      z.literal("failed"),
      z.literal("cancelled"),
      z.literal("max_steps_reached"),
      z.literal("interrupted"),
    ]),
  })
  .transform(({ run_id, ...rest }) => ({
    ...rest,
    runId: run_id,
  }));
