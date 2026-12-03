import { describe, expect, it } from "vitest";

import {
  conversationMessagesResponse,
  sendMessageResponse,
  streamRunCompletedSchema,
} from "./schemas";

describe("sendMessageResponse", () => {
  it("keeps the run id and assistant message", () => {
    const response = sendMessageResponse.parse({
      run_id: "run-1",
      message: {
        role: "assistant",
        content: "去西湖。",
      },
    });

    expect(response).toEqual({
      runId: "run-1",
      message: {
        role: "assistant",
        content: "去西湖。",
      },
    });
  });
});

describe("conversation message pagination", () => {
  it("maps the cursor page contract", () => {
    const page = conversationMessagesResponse.parse({
      items: [
        {
          id: "message-1",
          conversation_id: "conversation-1",
          role: "user",
          content: "杭州玩两天",
          created_at: "2026-12-03T00:00:00Z",
        },
      ],
      has_more: true,
      next_cursor: "cursor-1",
    });

    expect(page).toEqual({
      items: [
        {
          id: "message-1",
          conversationId: "conversation-1",
          role: "user",
          content: "杭州玩两天",
          createdAt: "2026-12-03T00:00:00Z",
        },
      ],
      hasMore: true,
      nextCursor: "cursor-1",
    });
  });

  it("rejects a page whose cursor contradicts has_more", () => {
    expect(() =>
      conversationMessagesResponse.parse({
        items: [],
        has_more: true,
        next_cursor: null,
      }),
    ).toThrow("next_cursor must be present");
  });
});

describe("streamRunCompletedSchema", () => {
  it("rejects completed messages with the wrong roles", () => {
    expect(() =>
      streamRunCompletedSchema.parse({
        runId: "run-1",
        userMessage: {
          id: "message-1",
          conversation_id: "conversation-1",
          role: "assistant",
          content: "Wrong role",
          created_at: "2026-12-03T00:00:00Z",
        },
        assistantMessage: {
          id: "message-2",
          conversation_id: "conversation-1",
          role: "assistant",
          content: "Reply",
          created_at: "2026-12-03T00:00:01Z",
        },
      }),
    ).toThrow();
  });
});
