import { describe, expect, it } from "vitest";

import {
  flattenMessageHistory,
  mergeCompletedExchange,
  type MessageHistoryCache,
} from "./messageCache";
import type { ConversationMessageResponse } from "./types";

const conversationId = "conversation-1";

const message = (
  id: string,
  role: "user" | "assistant",
  createdAt: string,
  content = id,
): ConversationMessageResponse => ({
  id,
  conversationId,
  role,
  content,
  createdAt,
});

describe("mergeCompletedExchange", () => {
  it("creates the first cache page for a new conversation", () => {
    const userMessage = message("user-1", "user", "2026-12-03T00:00:00Z");
    const assistantMessage = message(
      "assistant-1",
      "assistant",
      "2026-12-03T00:00:01Z",
    );

    const cache = mergeCompletedExchange(undefined, [
      userMessage,
      assistantMessage,
    ]);

    expect(cache).toEqual({
      pages: [
        {
          items: [userMessage, assistantMessage],
          hasMore: false,
          nextCursor: null,
        },
      ],
      pageParams: [null],
    });
  });

  it("updates messages by id without duplicating existing pages", () => {
    const existingUser = message(
      "user-1",
      "user",
      "2026-12-03T00:00:00Z",
      "Old optimistic content",
    );
    const existingAssistant = message(
      "assistant-old",
      "assistant",
      "2026-12-03T00:00:01Z",
    );
    const confirmedUser = {
      ...existingUser,
      content: "Persisted content",
    };
    const confirmedAssistant = message(
      "assistant-new",
      "assistant",
      "2026-12-03T00:00:02Z",
    );
    const cache: MessageHistoryCache = {
      pages: [
        {
          items: [existingUser, existingAssistant],
          hasMore: true,
          nextCursor: "older",
        },
        {
          items: [
            message("older-user", "user", "2026-12-02T00:00:00Z"),
            confirmedAssistant,
          ],
          hasMore: false,
          nextCursor: null,
        },
      ],
      pageParams: [null, "older"],
    };

    const merged = mergeCompletedExchange(cache, [
      confirmedUser,
      confirmedAssistant,
    ]);

    expect(merged.pages[0].items).toEqual([
      confirmedUser,
      existingAssistant,
      confirmedAssistant,
    ]);
    expect(merged.pages[1].items.map((item) => item.id)).toEqual([
      "older-user",
    ]);
    expect(merged.pageParams).toEqual([null, "older"]);
    expect(new Set(merged.pages.flatMap((page) => page.items.map(({ id }) => id))).size).toBe(
      merged.pages.flatMap((page) => page.items).length,
    );
    expect(
      [...merged.pages]
        .reverse()
        .flatMap((page) => page.items)
        .map((message) => message.id),
    ).toEqual([
      "older-user",
      "user-1",
      "assistant-old",
      "assistant-new",
    ]);
  });

  it("uses the message id to order equal timestamps", () => {
    const timestamp = "2026-12-03T00:00:00Z";
    const first = message("a", "user", timestamp);
    const second = message("b", "assistant", timestamp);

    const cache = mergeCompletedExchange(undefined, [second, first]);

    expect(cache.pages[0].items).toEqual([first, second]);
  });

  it("orders and deduplicates across page boundaries", () => {
    const latestPage = {
      items: [
        message("assistant-shanghai", "assistant", "2026-11-30T07:32:21.886990Z"),
        message("user-beijing", "user", "2026-12-03T10:09:12.456952Z"),
        message("assistant-beijing", "assistant", "2026-12-03T10:09:12.456959Z"),
      ],
      hasMore: true,
      nextCursor: "older",
    };
    const olderPage = {
      items: [
        message("user-tianjin", "user", "2026-11-30T07:27:30.505080Z"),
        message("assistant-tianjin", "assistant", "2026-11-30T07:27:30.505088Z"),
        message("user-shanghai", "user", "2026-11-30T07:32:21.886985Z"),
        message("user-shanghai", "user", "2026-11-30T07:32:21.886985Z"),
      ],
      hasMore: false,
      nextCursor: null,
    };

    const ordered = flattenMessageHistory({
      pages: [latestPage, olderPage],
    });

    expect(ordered.map(({ id }) => id)).toEqual([
      "user-tianjin",
      "assistant-tianjin",
      "user-shanghai",
      "assistant-shanghai",
      "user-beijing",
      "assistant-beijing",
    ]);
  });
});
