import { useEffect, useLayoutEffect, useRef } from "react";

import type { AuthState } from "@/components/auth";
import styles from "./Chat.module.css";
import { MessageContent } from "./MessageContent";
import scrollbarStyles from "@/shared/styles/scrollbar.module.css";
import type { ChatMessage } from "./types";

interface ConversationProps {
  auth: AuthState;
  messages?: readonly ChatMessage[];
  hasOlderMessages?: boolean;
  isLoadingOlderMessages?: boolean;
  onLoadOlderMessages?: () => void;
  isSending?: boolean;
  toolStatus?: string | null;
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
  hasOlderMessages = false,
  isLoadingOlderMessages = false,
  onLoadOlderMessages,
  isSending = false,
  toolStatus = null,
  sendError = null,
  errorTitle = "Message not sent. Your draft is restored so you can edit and try again.",
  onRetry,
  historyError = false,
  onRetryHistory,
  showWelcome = true,
}: ConversationProps) => {
  const conversationRef = useRef<HTMLElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const shouldStickToBottomRef = useRef(true);
  const latestMessage = messages.at(-1);
  const latestMessageKey = latestMessage
    ? latestMessage.id ?? `${latestMessage.role}:${latestMessage.content}`
    : null;
  const previousLatestMessageKeyRef = useRef<string | null>(null);

  useLayoutEffect(() => {
    const previousLatestMessageKey = previousLatestMessageKeyRef.current;
    previousLatestMessageKeyRef.current = latestMessageKey;

    if (
      latestMessageKey === null ||
      previousLatestMessageKey === latestMessageKey ||
      isLoadingOlderMessages
    ) {
      return;
    }

    const conversation = conversationRef.current;
    shouldStickToBottomRef.current = true;
    conversation?.scrollTo({
      top: conversation.scrollHeight,
      behavior: "auto",
    });
  }, [isLoadingOlderMessages, latestMessageKey]);

  useEffect(() => {
    const content = contentRef.current;

    if (!content || typeof ResizeObserver === "undefined") {
      return;
    }

    const observer = new ResizeObserver(() => {
      const conversation = conversationRef.current;

      if (
        !conversation ||
        isLoadingOlderMessages ||
        !shouldStickToBottomRef.current
      ) {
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
          conversation.scrollHeight -
            conversation.scrollTop -
            conversation.clientHeight <
          80;
      }}
    >
      <div ref={contentRef} className={styles.conversationContent}>
        {historyError ? (
          <div className={styles.errorNotice} role="alert">
            <strong>Could not load this conversation.</strong>
            <span>Please try again.</span>
            {onRetryHistory && (
              <button
                type="button"
                className={styles.retryButton}
                onClick={onRetryHistory}
              >
                Try again
              </button>
            )}
          </div>
        ) : (
          showWelcome && messages.length === 0 && (
            <div
              className={`${styles.messageRow} ${styles.welcomeRow}`}
              data-role="assistant"
            >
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
                  <small>
                    Planning is easier when you start with a feeling.
                  </small>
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

        {!historyError && hasOlderMessages && onLoadOlderMessages && (
          <button
            type="button"
            className={styles.loadOlderButton}
            disabled={isLoadingOlderMessages}
            onClick={onLoadOlderMessages}
          >
            {isLoadingOlderMessages
              ? "Loading older messages…"
              : "Load older messages"}
          </button>
        )}

        {!historyError &&
          messages.map((message, index) => (
            <article
              key={message.id ?? `${message.role}-${index}`}
              className={styles.messageRow}
              data-role={message.role}
              aria-label={
                message.role === "assistant"
                  ? "Assistant message"
                  : "Your message"
              }
            >
              <div
                className={`${styles.messageBubble} ${
                  message.role === "assistant"
                    ? styles.assistantMessage
                    : styles.userMessage
                }`}
              >
                <MessageContent
                  role={message.role}
                  content={message.content}
                />
              </div>
            </article>
          ))}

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
              <button
                type="button"
                className={styles.retryButton}
                onClick={onRetry}
              >
                Refresh conversation
              </button>
            )}
          </div>
        )}
      </div>
    </section>
  );
};
