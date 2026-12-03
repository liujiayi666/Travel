import type { ReactNode } from "react";
import { Link, type LinkProps } from "react-router";
import { ButtonContent } from "./ButtonContent";
import {
  getButtonClassName,
  isIconButtonSize,
} from "./buttonStyles";
import type { ButtonSize, ButtonVariant } from "./types";

export interface ButtonLinkProps
  extends Omit<LinkProps, "className" | "children"> {
  className?: string;
  children?: ReactNode;
  variant?: ButtonVariant;
  size?: ButtonSize;
  iconSrc?: string;
  iconPosition?: "start" | "end";
  state?: "default" | "selected";
}

export const ButtonLink = ({
  className,
  children,
  variant = "ghost",
  size = "md",
  iconSrc,
  iconPosition = "start",
  state = "default",
  ...props
}: ButtonLinkProps) => {
  const iconOnly = isIconButtonSize(size);

  return (
    <Link
      className={getButtonClassName(variant, size, className)}
      data-icon-only={iconOnly || undefined}
      data-active={state === "selected" ? "true" : undefined}
      {...props}
    >
      <ButtonContent
        size={size}
        iconSrc={iconSrc}
        iconPosition={iconPosition}
      >
        {children}
      </ButtonContent>
    </Link>
  );
};
