import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { Conversation } from "./Conversation";

const auth = {
  status: "authenticated" as const,
  user: {
    id: "user-1",
    displayName: "gaga",
    email: "gaga@example.com",
    createdAt: "2026-11-12T00:00:00Z",
  },
};

describe("Conversation scrolling", () => {
  const scrollTo = vi.fn();

  beforeEach(() => {
    Object.defineProperty(HTMLElement.prototype, "scrollTo", {
      configurable: true,
      value: scrollTo,
    });
  });

  afterEach(() => {
    scrollTo.mockReset();
    vi.unstubAllGlobals();
  });

  it("scrolls to the latest message when a conversation opens", () => {
    render(
      <Conversation
        auth={auth}
        messages={[
          {
            id: "message-1",
            role: "assistant",
            content: "Welcome to Hangzhou.",
          },
        ]}
      />,
    );

    expect(scrollTo).toHaveBeenCalledWith({
      top: expect.any(Number),
      behavior: "auto",
    });
  });

  it("keeps the latest streamed content in view as it grows", () => {
    const { rerender } = render(
      <Conversation
        auth={auth}
        messages={[
          { role: "user", content: "Plan a weekend in Hangzhou." },
          { role: "assistant", content: "Start at West Lake." },
        ]}
        isSending
      />,
    );

    scrollTo.mockClear();

    rerender(
      <Conversation
        auth={auth}
        messages={[
          { role: "user", content: "Plan a weekend in Hangzhou." },
          {
            role: "assistant",
            content: "Start at West Lake, then visit Lingyin Temple.",
          },
        ]}
        isSending
      />,
    );

    expect(scrollTo).toHaveBeenCalledWith({
      top: expect.any(Number),
      behavior: "auto",
    });
  });

  it("keeps the bottom visible when rendered content grows after loading", () => {
    let triggerResize = () => {};

    class ResizeObserverMock {
      observe = vi.fn();
      unobserve = vi.fn();
      disconnect = vi.fn();

      constructor(callback: ResizeObserverCallback) {
        triggerResize = () => callback([], this);
      }
    }

    vi.stubGlobal("ResizeObserver", ResizeObserverMock);

    render(
      <Conversation
        auth={auth}
        messages={[
          { role: "assistant", content: "A long rendered itinerary." },
        ]}
      />,
    );

    scrollTo.mockClear();
    triggerResize();

    expect(scrollTo).toHaveBeenCalledWith({
      top: expect.any(Number),
      behavior: "auto",
    });
  });

  it("keeps the reading position when older messages are prepended", () => {
    const loadOlderMessages = vi.fn().mockResolvedValue(undefined);
    const { container, rerender } = render(
      <Conversation
        auth={auth}
        messages={[
          {
            id: "message-2",
            role: "assistant",
            content: "Current message",
          },
        ]}
        olderMessages={{ status: "ready", load: loadOlderMessages }}
      />,
    );
    const conversation = container.querySelector("section") as HTMLElement;
    let scrollHeight = 1000;

    Object.defineProperty(conversation, "scrollHeight", {
      configurable: true,
      get: () => scrollHeight,
    });
    Object.defineProperty(conversation, "scrollTop", {
      configurable: true,
      writable: true,
      value: 200,
    });
    scrollTo.mockClear();

    fireEvent.click(
      screen.getByRole("button", { name: "Load older messages" }),
    );
    expect(loadOlderMessages).toHaveBeenCalledOnce();

    scrollHeight = 1300;
    rerender(
      <Conversation
        auth={auth}
        messages={[
          {
            id: "message-1",
            role: "user",
            content: "Older message",
          },
          {
            id: "message-2",
            role: "assistant",
            content: "Current message",
          },
        ]}
        olderMessages={{ status: "ready", load: loadOlderMessages }}
      />,
    );

    expect(scrollTo).toHaveBeenCalledWith({
      top: 500,
      behavior: "auto",
    });
  });

  it("does not force the reader to the bottom when a background reply arrives", () => {
    const { container, rerender } = render(
      <Conversation
        auth={auth}
        messages={[
          { id: "message-1", role: "user", content: "Plan a trip." },
          { id: "message-2", role: "assistant", content: "First reply." },
        ]}
      />,
    );
    const conversation = container.querySelector("section") as HTMLElement;

    Object.defineProperty(conversation, "scrollHeight", {
      configurable: true,
      value: 1000,
    });
    Object.defineProperty(conversation, "clientHeight", {
      configurable: true,
      value: 500,
    });
    conversation.scrollTop = 350;
    fireEvent.scroll(conversation);
    scrollTo.mockClear();

    rerender(
      <Conversation
        auth={auth}
        messages={[
          { id: "message-1", role: "user", content: "Plan a trip." },
          { id: "message-2", role: "assistant", content: "First reply." },
          { id: "message-3", role: "assistant", content: "Later reply." },
        ]}
      />,
    );

    expect(scrollTo).not.toHaveBeenCalled();
  });

  it("keeps the reader in place when they send while reading history", () => {
    const { container, rerender } = render(
      <Conversation
        auth={auth}
        messages={[
          { id: "message-1", role: "user", content: "Plan a trip." },
          { id: "message-2", role: "assistant", content: "First reply." },
        ]}
      />,
    );
    const conversation = container.querySelector("section") as HTMLElement;

    Object.defineProperty(conversation, "scrollHeight", {
      configurable: true,
      value: 1000,
    });
    Object.defineProperty(conversation, "clientHeight", {
      configurable: true,
      value: 500,
    });
    conversation.scrollTop = 350;
    fireEvent.scroll(conversation);
    scrollTo.mockClear();

    rerender(
      <Conversation
        auth={auth}
        messages={[
          { id: "message-1", role: "user", content: "Plan a trip." },
          { id: "message-2", role: "assistant", content: "First reply." },
          { id: "message-3", role: "user", content: "Add a museum." },
        ]}
      />,
    );

    expect(scrollTo).not.toHaveBeenCalled();
  });

  it("automatically requests only one older page while a request is pending", async () => {
    let intersectionCallback: IntersectionObserverCallback = () => {};
    let resolveOlder!: () => void;
    const loadOlderMessages = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveOlder = resolve;
        }),
    );

    class IntersectionObserverMock {
      observe = vi.fn();
      disconnect = vi.fn();
      unobserve = vi.fn();

      constructor(callback: IntersectionObserverCallback) {
        intersectionCallback = callback;
      }
    }

    vi.stubGlobal("IntersectionObserver", IntersectionObserverMock);
    render(
      <Conversation
        auth={auth}
        messages={[
          { id: "message-1", role: "user", content: "Plan a trip." },
        ]}
        olderMessages={{ status: "ready", load: loadOlderMessages }}
      />,
    );

    intersectionCallback(
      [{ isIntersecting: true } as IntersectionObserverEntry],
      {} as IntersectionObserver,
    );
    intersectionCallback(
      [{ isIntersecting: true } as IntersectionObserverEntry],
      {} as IntersectionObserver,
    );

    expect(loadOlderMessages).toHaveBeenCalledOnce();
    resolveOlder();
    await Promise.resolve();
  });

  it("waits for an explicit retry after an older-page failure", () => {
    let intersectionCallback: IntersectionObserverCallback = () => {};

    class IntersectionObserverMock {
      observe = vi.fn();
      disconnect = vi.fn();
      unobserve = vi.fn();

      constructor(callback: IntersectionObserverCallback) {
        intersectionCallback = callback;
      }
    }

    vi.stubGlobal("IntersectionObserver", IntersectionObserverMock);
    const loadOlderMessages = vi.fn();
    render(
      <Conversation
        auth={auth}
        messages={[
          { id: "message-1", role: "user", content: "Plan a trip." },
        ]}
        olderMessages={{ status: "error", load: loadOlderMessages }}
      />,
    );

    intersectionCallback(
      [{ isIntersecting: true } as IntersectionObserverEntry],
      {} as IntersectionObserver,
    );

    expect(loadOlderMessages).not.toHaveBeenCalled();
    expect(
      screen.getByText("Could not load older messages. Try again."),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Retry older messages" }),
    );
    expect(loadOlderMessages).toHaveBeenCalledOnce();
  });
});
