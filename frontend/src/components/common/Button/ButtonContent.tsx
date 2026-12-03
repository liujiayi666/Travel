import type { ReactNode } from "react";
import { Icon } from "@/components/common/Icon";
import { getButtonIconSize, isIconButtonSize } from "./buttonStyles";
import type { ButtonSize } from "./types";
import styles from "./Button.module.css";

interface ButtonContentProps {
  size: ButtonSize;
  iconSrc?: string;
  iconPosition: "start" | "end";
  children?: ReactNode;
}

export const ButtonContent = ({
  size,
  iconSrc,
  iconPosition,
  children,
}: ButtonContentProps) => {
  const iconElement = iconSrc ? (
    <Icon
      src={iconSrc}
      size={getButtonIconSize(size)}
    />
  ) : null;

  if (isIconButtonSize(size)) {
    return iconElement;
  }

  return (
    <>
      {iconPosition === "start" && iconElement}
      {children !== undefined && (
        <span className={styles.label}>{children}</span>
      )}
      {iconPosition === "end" && iconElement}
    </>
  );
};
