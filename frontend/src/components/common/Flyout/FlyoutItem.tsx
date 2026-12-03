import type { ReactNode } from "react";
import styles from "./Flyout.module.css";

interface FlyoutItemProps {
  children: ReactNode;
  state?: "default" | "selected";
}

export const FlyoutItem = ({
  children,
  state = "default",
}: FlyoutItemProps) => (
  <li className={styles.item} data-state={state}>
    {children}
  </li>
);
