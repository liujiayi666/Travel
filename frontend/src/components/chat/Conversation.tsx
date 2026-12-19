import { useEffect, useEffectEvent, useLayoutEffect, useRef, type ReactNode } from "react";

import type { AuthState } from "@/components/auth";
import styles from "./Chat.module.css";
import { ItineraryPreviewCard } from "./ItineraryPreviewCard";
import { MessageContent } from "./MessageContent";
import scrollbarStyles from "@/shared/styles/scrollbar.module.css";
import type { ChatMessage } from "./types";

const BOTTOM_STICK_THRESHOLD_PX = 120;

type LoadOlderMessages = () => Promise<unknown> | void;

export type OlderMessagesState =
  | { status: "unavailable" }
  | {
      status: "ready" | "loading" | "error";
      load: LoadOlderMessages;
    };

const NO_OLDER_MESSAGES: OlderMessagesState = { status: "unavailable" };

interface ConversationProps {
  auth: AuthState;
  messages?: readonly ChatMessage[];
  olderMessages?: OlderMessagesState;
  isSending?: boolean;
  toolStatus?: string | null;
  interruptPrompt?: ReactNode;
  sendError?: string | null;
  errorTitle?: string;
  onRetry?: () => void;
  historyError?: boolean;
  onRetryHistory?: () => void;
  showWelcome?: boolean;
}

export const Conversation = ({
  auth,
  messages = [],
  olderMessages = NO_OLDER_MESSAGES,
  isSending = false,
  toolStatus = null,
  interruptPrompt = null,
  sendError = null,
  errorTitle = "Message not sent. Your draft is restored so you can edit and try again.",
  onRetry,
  historyError = false,
  onRetryHistory,
  showWelcome = true,
}: ConversationProps) => {
  const conversationRef = useRef<HTMLElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const historySentinelRef = useRef<HTMLDivElement>(null);
  const shouldStickToBottomRef = useRef(true);
  const pendingScrollAnchorRef = useRef<{
    scrollHeight: number;
    scrollTop: number;
  } | null>(null);
  const loadingOlderRequestRef = useRef(false);
  const isLoadingOlderMessages = olderMessages.status === "loading";
  const olderMessagesError = olderMessages.status === "error";
  const onLoadOlderMessages =
    olderMessages.status === "unavailable" ? undefined : olderMessages.load;
  const latestMessage = messages.at(-1);
  const latestMessageKey = latestMessage
    ? (latestMessage.id ?? `${latestMessage.role}:${latestMessage.content}`)
    : null;
  const previousLatestMessageKeyRef = useRef<string | null>(null);

  useLayoutEffect(() => {
    const previousLatestMessageKey = previousLatestMessageKeyRef.current;
    previousLatestMessageKeyRef.current = latestMessageKey;
    const conversation = conversationRef.current;

    if (!conversation) {
      return;
    }

    const pendingScrollAnchor = pendingScrollAnchorRef.current;
    if (pendingScrollAnchor && !isLoadingOlderMessages) {
      conversation.scrollTo({
        top:
          pendingScrollAnchor.scrollTop +
          conversation.scrollHeight -
          pendingScrollAnchor.scrollHeight,
        behavior: "auto",
      });
      pendingScrollAnchorRef.current = null;
      return;
    }

    if (
      latestMessageKey === null ||
      previousLatestMessageKey === latestMessageKey ||
      isLoadingOlderMessages
    ) {
      return;
    }

    if (previousLatestMessageKey !== null && !shouldStickToBottomRef.current) {
      return;
    }

    shouldStickToBottomRef.current = true;
    conversation.scrollTo({
      top: conversation.scrollHeight,
      behavior: "auto",
    });
  }, [isLoadingOlderMessages, latestMessageKey, messages.length]);

  const beginLoadingOlderMessages = () => {
    const conversation = conversationRef.current;

    if (
      !conversation ||
      olderMessages.status === "unavailable" ||
      isLoadingOlderMessages ||
      loadingOlderRequestRef.current ||
      !onLoadOlderMessages
    ) {
      return;
    }

    loadingOlderRequestRef.current = true;
    shouldStickToBottomRef.current = false;
    pendingScrollAnchorRef.current = {
      scrollHeight: conversation.scrollHeight,
      scrollTop: conversation.scrollTop,
    };

    try {
      const result = onLoadOlderMessages();
      if (result) {
        void result.finally(() => {
          loadingOlderRequestRef.current = false;
        });
      } else {
        loadingOlderRequestRef.current = false;
      }
    } catch {
      loadingOlderRequestRef.current = false;
      pendingScrollAnchorRef.current = null;
    }
  };

  const requestOlderMessagesFromEffect = useEffectEvent(() => {
    if (!olderMessagesError) {
      beginLoadingOlderMessages();
    }
  });

  useEffect(() => {
    const conversation = conversationRef.current;
    const sentinel = historySentinelRef.current;

    if (
      !conversation ||
      !sentinel ||
      olderMessages.status === "unavailable" ||
      typeof IntersectionObserver === "undefined"
    ) {
      return;
    }

    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          requestOlderMessagesFromEffect();
        }
      },
      {
        root: conversation,
        rootMargin: "160px 0px 0px",
      },
    );

    observer.observe(sentinel);
    return () => observer.disconnect();
  }, [olderMessages.status]);

  useEffect(() => {
    const content = contentRef.current;

    if (!content || typeof ResizeObserver === "undefined") {
      return;
    }

    const observer = new ResizeObserver(() => {
      const conversation = conversationRef.current;

      if (!conversation || isLoadingOlderMessages || !shouldStickToBottomRef.current) {
        return;
      }

      conversation.scrollTo({
        top: conversation.scrollHeight,
        behavior: "auto",
      });
    });

    observer.observe(content);
    return () => observer.disconnect();
  }, [isLoadingOlderMessages]);

  return (
    <section
      ref={conversationRef}
      className={`${styles.conversation} ${scrollbarStyles.scrollbar}`}
      aria-live="polite"
      onScroll={() => {
        const conversation = conversationRef.current;

        if (!conversation) {
          return;
        }

        shouldStickToBottomRef.current =
          conversation.scrollHeight - conversation.scrollTop - conversation.clientHeight <
          BOTTOM_STICK_THRESHOLD_PX;
      }}
    >
      <div ref={contentRef} className={styles.conversationContent}>
        {historyError ? (
          <div className={styles.errorNotice} role="alert">
            <strong>Could not load this conversation.</strong>
            <span>Please try again.</span>
            {onRetryHistory && (
              <button type="button" className={styles.retryButton} onClick={onRetryHistory}>
                Try again
              </button>
            )}
          </div>
        ) : (
          showWelcome &&
          messages.length === 0 && (
            <div className={`${styles.messageRow} ${styles.welcomeRow}`} data-role="assistant">
              <div
                className={`${styles.messageBubble} ${styles.assistantMessage} ${styles.welcomeMessage}`}
              >
                <span className={styles.assistantAvatar} aria-hidden="true">
                  ✦
                </span>
                <div>
                  <p>
                    {auth.status === "authenticated"
                      ? `Hi, ${auth.user.displayName}. Where are you thinking of going?`
                      : "Where are you thinking of going?"}
                  </p>
                  <small>Planning is easier when you start with a feeling.</small>
                </div>
              </div>
            </div>
          )
        )}

        {!historyError && auth.status === "checking" && (
          <p className={styles.status}>Restoring your session…</p>
        )}

        {!historyError && auth.status === "error" && (
          <div className={styles.errorNotice} role="alert">
            <strong>We could not confirm your session.</strong>
            <span>{auth.message}</span>
          </div>
        )}

        {!historyError && olderMessages.status !== "unavailable" && (
          <>
            <div ref={historySentinelRef} className={styles.historySentinel} aria-hidden="true" />
            {olderMessagesError && (
              <p className={styles.loadOlderError} role="alert">
                Could not load older messages. Try again.
              </p>
            )}
            <button
              type="button"
              className={styles.loadOlderButton}
              disabled={isLoadingOlderMessages}
              onClick={beginLoadingOlderMessages}
            >
              {isLoadingOlderMessages
                ? "Loading older messages…"
                : olderMessagesError
                  ? "Retry older messages"
                  : "Load older messages"}
            </button>
          </>
        )}

        {!historyError &&
          messages.map((message, index) => {
            const messageBubble = (
              <div
                className={`${styles.messageBubble} ${
                  message.role === "assistant" ? styles.assistantMessage : styles.userMessage
                }`}
              >
                <MessageContent role={message.role} content={message.content} />
                {message.status === "cancelled" && <small>Generation stopped</small>}
              </div>
            );

            return (
              <article
                key={message.id ?? `${message.role}-${index}`}
                className={styles.messageRow}
                data-role={message.role}
                aria-label={message.role === "assistant" ? "Assistant message" : "Your message"}
              >
                {message.artifact ? (
                  <div className={styles.artifactStack}>
                    {messageBubble}
                    <ItineraryPreviewCard artifact={message.artifact} />
                  </div>
                ) : (
                  messageBubble
                )}
              </article>
            );
          })}

        {!historyError && interruptPrompt}

        {!historyError && isSending && (
          <p className={styles.status} role="status">
            {toolStatus ?? "Thinking…"}
          </p>
        )}

        {!historyError && sendError && (
          <div className={styles.errorNotice} role="alert">
            <strong>{errorTitle}</strong>
            <span>{sendError}</span>
            {onRetry && (
              <button type="button" className={styles.retryButton} onClick={onRetry}>
                Refresh conversation
              </button>
            )}
          </div>
        )}
      </div>
    </section>
  );
};
