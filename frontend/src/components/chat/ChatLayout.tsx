import type { ReactNode } from "react";

import styles from "./Chat.module.css";

export type ChatLayoutVariant = "empty" | "conversation";

interface ChatLayoutProps {
  variant: ChatLayoutVariant;
  header?: ReactNode;
  children: ReactNode;
}

export const ChatLayout = ({
  variant,
  header,
  children,
}: ChatLayoutProps) => (
  <section
    className={`${styles.section} ${
      variant === "empty" ? styles.centeredSection : ""
    }`}
    data-chat-layout={variant}
  >
    <header className={styles.header}>{header}</header>
    {children}
  </section>
);
