import type { ReactNode } from "react";
import styles from "./Flyout.module.css";

interface FlyoutEmptyProps {
  children: ReactNode;
  tone?: "default" | "danger";
  role?: "status" | "alert";
}

export const FlyoutEmpty = ({
  children,
  tone = "default",
  role,
}: FlyoutEmptyProps) => (
  <p
    className={`${styles.empty} ${
      tone === "danger" ? styles.emptyDanger : ""
    }`}
    role={role}
  >
    {children}
  </p>
);
