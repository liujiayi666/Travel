import type { InfiniteData } from "@tanstack/react-query";

import type {
  ConversationMessageResponse,
  ConversationMessagesResponse,
} from "./types";

export type MessageHistoryCache = InfiniteData<
  ConversationMessagesResponse,
  string | null
>;

const EMPTY_PAGE: ConversationMessagesResponse = {
  items: [],
  hasMore: false,
  nextCursor: null,
};

const compareMessages = (
  left: ConversationMessageResponse,
  right: ConversationMessageResponse,
) => {
  const timestampDifference =
    Date.parse(left.createdAt) - Date.parse(right.createdAt);

  if (timestampDifference !== 0) {
    return timestampDifference;
  }

  const fractionalMicroseconds = (timestamp: string) => {
    const fraction = timestamp.match(/\.(\d+)/)?.[1] ?? "";
    return Number(fraction.padEnd(6, "0").slice(0, 6));
  };
  const fractionalDifference =
    fractionalMicroseconds(left.createdAt) -
    fractionalMicroseconds(right.createdAt);

  if (fractionalDifference !== 0) {
    return fractionalDifference;
  }

  return left.id.localeCompare(right.id);
};

export const flattenMessageHistory = (
  cache: { pages: readonly ConversationMessagesResponse[] } | undefined,
): ConversationMessageResponse[] => {
  const messagesById = new Map<string, ConversationMessageResponse>();

  for (const page of cache?.pages ?? []) {
    for (const message of page.items) {
      if (!messagesById.has(message.id)) {
        messagesById.set(message.id, message);
      }
    }
  }

  return [...messagesById.values()].sort(compareMessages);
};

const deduplicatePages = (
  pages: readonly ConversationMessageResponse[][],
): ConversationMessageResponse[][] => {
  const seenIds = new Set<string>();

  return pages.map((messages) =>
    messages.filter((message) => {
      if (seenIds.has(message.id)) {
        return false;
      }

      seenIds.add(message.id);
      return true;
    }),
  );
};

export const mergeCompletedExchange = (
  cache: MessageHistoryCache | undefined,
  completedMessages: readonly [ConversationMessageResponse, ConversationMessageResponse],
): MessageHistoryCache => {
  const basePages =
    cache?.pages?.map((page) => page.items) ?? [EMPTY_PAGE.items];
  const completedIds = new Set(completedMessages.map((message) => message.id));
  const pagesWithoutCompletedMessages = basePages.map((messages) =>
    messages.filter((message) => !completedIds.has(message.id)),
  );
  const pages = deduplicatePages(pagesWithoutCompletedMessages);

  pages[0] = [...pages[0], ...completedMessages].sort(compareMessages);

  return {
    pages: pages.map((items, index) => ({
      ...(cache?.pages[index] ?? EMPTY_PAGE),
      items,
    })),
    pageParams: cache?.pageParams ?? [null],
  };
};
