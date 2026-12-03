import {
  useLayoutEffect,
  useRef,
  type ReactNode,
} from "react";

import scrollbarStyles from "@/shared/styles/scrollbar.module.css";
import styles from "./Chat.module.css";

export type ComposerPhase = "ready" | "checking" | "sending" | "error";

export interface ComposerState {
  draft: string;
  phase: ComposerPhase;
  canStop: boolean;
}

export interface ComposerActions {
  changeDraft: (draft: string) => void;
  submit: (message: string) => void;
  stop: () => void;
}

export interface ComposerProps {
  state: ComposerState;
  actions: ComposerActions;
  startActions?: ReactNode;
  endActions?: ReactNode;
}

const COMPOSER_MAX_TEXTAREA_HEIGHT = 500;

const resizeComposerTextarea = (
  textarea: HTMLTextAreaElement,
  maxHeight: number,
) => {
  textarea.dataset.multiline = "false";
  textarea.form?.setAttribute("data-multiline", "false");
  textarea.style.height = "auto";

  const computedStyle = getComputedStyle(textarea);
  const lineHeight =
    Number.parseFloat(computedStyle.lineHeight) || 26;
  const verticalPadding =
    (Number.parseFloat(computedStyle.paddingTop) || 0) +
    (Number.parseFloat(computedStyle.paddingBottom) || 0);
  const contentHeight = textarea.scrollHeight - verticalPadding;

  const isMultiline = contentHeight > lineHeight * 1.5;
  textarea.dataset.multiline = String(isMultiline);
  textarea.form?.setAttribute(
    "data-multiline",
    String(isMultiline),
  );
  textarea.style.height = "auto";

  const nextHeight = Math.min(textarea.scrollHeight, maxHeight);
  textarea.style.height = `${nextHeight}px`;
  textarea.style.overflowY =
    textarea.scrollHeight > maxHeight ? "auto" : "hidden";
};

export const Composer = ({
  state,
  actions,
  startActions,
  endActions,
}: ComposerProps) => {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const submitDisabled = state.phase !== "ready" || state.draft.trim().length === 0;

  useLayoutEffect(() => {
    const textarea = textareaRef.current;

    if (textarea) {
      resizeComposerTextarea(textarea, COMPOSER_MAX_TEXTAREA_HEIGHT);
    }
  }, [state.draft]);

  return (
    <div className={styles.composerArea}>
      <form
        className={styles.composer}
        onSubmit={(event) => {
          event.preventDefault();
          actions.submit(state.draft);
        }}
      >
        <textarea
          ref={textareaRef}
          className={scrollbarStyles.scrollbar}
          rows={1}
          name="tripPrompt"
          aria-label="Describe your trip"
          placeholder="Planning your trip…"
          enterKeyHint="send"
          maxLength={4000}
          disabled={state.phase === "sending"}
          value={state.draft}
          onChange={(event) => actions.changeDraft(event.target.value)}
          onKeyDown={(event) => {
            if (
              event.key !== "Enter" ||
              event.shiftKey ||
              event.nativeEvent.isComposing
            ) {
              return;
            }

            event.preventDefault();
            if (!submitDisabled) {
              actions.submit(state.draft);
            }
          }}
        />
        {startActions && (
          <div
            className={styles.composerActions}
            data-position="start"
          >
            {startActions}
          </div>
        )}
        <div
          className={styles.composerActions}
          data-position="end"
        >
          {endActions}
          {state.canStop ? (
            <button
              type="button"
              aria-label="Stop generating"
              onClick={actions.stop}
            >
              ■
            </button>
          ) : (
            <button
              type="submit"
              aria-label={
                state.phase === "sending"
                  ? "Sending message"
                  : "Start planning"
              }
              disabled={submitDisabled}
            >
              ↑
            </button>
          )}
        </div>
      </form>
      <p>Travel Copilot can make mistakes. Check important details.</p>
    </div>
  );
};
