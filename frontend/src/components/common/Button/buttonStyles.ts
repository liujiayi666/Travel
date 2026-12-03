import type { IconSize } from "@/components/common/Icon";
import styles from "./Button.module.css";
import type { ButtonSize, ButtonVariant } from "./types";

const variantClassNames: Record<ButtonVariant, string> = {
  primary: styles.primary,
  secondary: styles.secondary,
  ghost: styles.ghost,
  danger: styles.danger,
};

const sizeClassNames: Record<ButtonSize, string> = {
  sm: styles.sm,
  md: styles.md,
  lg: styles.lg,
  "icon-sm": styles.iconSm,
  "icon-md": styles.iconMd,
  "icon-lg": styles.iconLg,
};

const iconSizes: Record<ButtonSize, IconSize> = {
  sm: "sm",
  md: "md",
  lg: "md",
  "icon-sm": "sm",
  "icon-md": "md",
  "icon-lg": "lg",
};

export const getButtonClassName = (
  variant: ButtonVariant,
  size: ButtonSize,
  className?: string,
) =>
  [styles.button, variantClassNames[variant], sizeClassNames[size], className]
    .filter(Boolean)
    .join(" ");

export const getButtonIconSize = (size: ButtonSize) => iconSizes[size];

export const isIconButtonSize = (size: ButtonSize) =>
  size.startsWith("icon-");
