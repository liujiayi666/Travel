import type { ReactNode } from "react";
import styles from "./AppShell.module.css";

export const NavigationContents = ({ children }: { children: ReactNode }) => (
  <div className={styles.sidebarContent}>{children}</div>
);
