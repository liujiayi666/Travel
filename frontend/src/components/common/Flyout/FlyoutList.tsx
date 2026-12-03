import type { ReactNode } from "react";
import styles from "./Flyout.module.css";

interface FlyoutListProps {
  children: ReactNode;
  ariaLabel?: string;
}

export const FlyoutList = ({ children, ariaLabel }: FlyoutListProps) => {
  const list = <ul className={styles.list}>{children}</ul>;

  return ariaLabel ? (
    <nav aria-label={ariaLabel}>{list}</nav>
  ) : (
    list
  );
};
