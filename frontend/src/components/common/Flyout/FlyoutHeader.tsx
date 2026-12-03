import type { ReactNode } from "react";
import styles from "./Flyout.module.css";

export const FlyoutHeader = ({ children }: { children: ReactNode }) => (
  <p className={styles.header}>{children}</p>
);
