import { lazy, Suspense, type ComponentType } from "react";

import type { ChatMessage } from "./types";
import styles from "./MessageContent.module.css";

const assistantMarkdownModules = import.meta.glob<{
  default: ComponentType<{ content: string }>;
}>("./AssistantMarkdown.tsx");
const AssistantMarkdown = lazy(async () => {
  const module =
    await assistantMarkdownModules["./AssistantMarkdown.tsx"]();
  return module;
});

interface MessageContentProps {
  role: ChatMessage["role"];
  content: string;
}

export const MessageContent = ({
  role,
  content,
}: MessageContentProps) => {
  if (role === "user") {
    return (
      <div className={`${styles.content} ${styles.plainText}`}>
        {content}
      </div>
    );
  }

  return (
    <div className={`${styles.content} ${styles.markdown}`}>
      <Suspense
        fallback={
          <div className={styles.plainText}>
            {content}
          </div>
        }
      >
        <AssistantMarkdown content={content} />
      </Suspense>
    </div>
  );
};
