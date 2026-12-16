import { EventType } from "@ag-ui/core";
import { firstValueFrom, toArray } from "rxjs";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  getConversationMessageList,
  streamMessage,
} from "./requests";

const fetchMock = vi.fn();
const encoder = new TextEncoder();
const conversationId = "19b20fdc-511c-4f9c-8d7e-3b8d7d85f8c0";

function streamResponse(body: string): Response {
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(encoder.encode(body));
      controller.close();
    },
  });

  return new Response(stream, {
    status: 200,
    headers: {
      "Content-Type": "text/event-stream",
    },
  });
}

function sse(event: object): string {
  return `data: ${JSON.stringify(event)}\n\n`;
}

describe("streamMessage", () => {
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends RunAgentInput and yields AG-UI events", async () => {
    fetchMock.mockResolvedValue(
      streamResponse(
        [
          sse({
            type: EventType.RUN_STARTED,
            threadId: conversationId,
            runId: "server-run-1",
          }),
          sse({
            type: EventType.TEXT_MESSAGE_START,
            messageId: "assistant-message-1",
            role: "assistant",
          }),
          sse({
            type: EventType.TEXT_MESSAGE_CONTENT,
            messageId: "assistant-message-1",
            delta: "先去西湖。",
          }),
          sse({
            type: EventType.TEXT_MESSAGE_END,
            messageId: "assistant-message-1",
          }),
          sse({
            type: EventType.RUN_FINISHED,
            threadId: conversationId,
            runId: "server-run-1",
          }),
        ].join(""),
      ),
    );
    const controller = new AbortController();
    const events = await firstValueFrom(
      streamMessage(
        { kind: "message", content: "杭州玩两天" },
        conversationId,
        { signal: controller.signal },
      ).pipe(toArray()),
    );

    expect(events.map((event) => event.type)).toEqual([
      EventType.RUN_STARTED,
      EventType.TEXT_MESSAGE_START,
      EventType.TEXT_MESSAGE_CONTENT,
      EventType.TEXT_MESSAGE_END,
      EventType.RUN_FINISHED,
    ]);

    const [url, init] = fetchMock.mock.calls[0] as [
      string,
      RequestInit,
    ];
    expect(url).toBe(
      `/api/v1/conversations/${conversationId}/messages/stream`,
    );
    expect(init.method).toBe("POST");
    expect(init.signal).toBeInstanceOf(AbortSignal);

    const body = JSON.parse(String(init.body)) as {
      threadId: string;
      runId: string;
      messages: Array<{ role: string; content: string }>;
    };

    expect(body.threadId).toBe(conversationId);
    expect(body.runId).toEqual(expect.any(String));
    expect(body.messages).toEqual([
      expect.objectContaining({
        role: "user",
        content: "杭州玩两天",
      }),
    ]);
  });
});

describe("streamMessage resume input", () => {
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("sends a resume entry on the same thread with a new run id", async () => {
    fetchMock.mockResolvedValue(
      streamResponse(
        [
          sse({
            type: EventType.RUN_STARTED,
            threadId: conversationId,
            runId: "server-run-2",
          }),
          sse({
            type: EventType.RUN_FINISHED,
            threadId: conversationId,
            runId: "server-run-2",
          }),
        ].join(""),
      ),
    );

    const events = await firstValueFrom(
      streamMessage(
        {
          kind: "resume",
          entry: {
            interruptId: "budget-interrupt-1",
            status: "resolved",
            payload: {
              action: "raise_budget",
              new_budget: "6200",
            },
          },
        },
        conversationId,
      ).pipe(toArray()),
    );

    expect(events.map((event) => event.type)).toEqual([
      EventType.RUN_STARTED,
      EventType.RUN_FINISHED,
    ]);

    const [url, init] = fetchMock.mock.calls[0] as [
      string,
      RequestInit,
    ];
    expect(url).toBe(
      `/api/v1/conversations/${conversationId}/messages/stream`,
    );
    expect(init.method).toBe("POST");

    const body = JSON.parse(String(init.body)) as {
      threadId: string;
      runId: string;
      messages: unknown[];
      resume: unknown[];
    };

    expect(body.threadId).toBe(conversationId);
    expect(body.runId).toEqual(expect.any(String));
    expect(body.messages).toEqual([]);
    expect(body.resume).toEqual([
      {
        interruptId: "budget-interrupt-1",
        status: "resolved",
        payload: {
          action: "raise_budget",
          new_budget: "6200",
        },
      },
    ]);
  });
});

describe("getConversationMessageList", () => {
  beforeEach(() => {
    fetchMock.mockReset();
    vi.stubGlobal("fetch", fetchMock);
  });

  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("keeps the existing cursor pagination contract", async () => {
    fetchMock.mockResolvedValue(
      new Response(
        JSON.stringify({
          items: [],
          has_more: false,
          next_cursor: null,
        }),
        {
          status: 200,
          headers: {
            "Content-Type": "application/json",
          },
        },
      ),
    );

    await expect(
      getConversationMessageList(conversationId, {
        limit: 20,
        cursor: "cursor-value",
      }),
    ).resolves.toEqual({
      items: [],
      hasMore: false,
      nextCursor: null,
    });

    expect(fetchMock).toHaveBeenCalledWith(
      `/api/v1/conversations/${conversationId}/messages?limit=20&cursor=cursor-value`,
      expect.any(Object),
    );
  });
});
