import type { ReactNode } from "react";

import styles from "./Chat.module.css";

interface ChatHeaderProps {
  title: string;
  leadingAction?: ReactNode;
  actions?: ReactNode;
}

export const ChatHeader = ({
  title,
  leadingAction,
  actions,
}: ChatHeaderProps) => (
  <div className={styles.headerContent}>
    <div className={styles.headerTitleGroup}>
      {leadingAction}
      <h1 title={title}>{title}</h1>
    </div>
    {actions && (
      <div className={styles.headerActions}>{actions}</div>
    )}
  </div>
);
