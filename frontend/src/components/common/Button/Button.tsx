import type {
  ButtonHTMLAttributes,
  Ref,
} from "react";
import { ButtonContent } from "./ButtonContent";
import {
  getButtonClassName,
  isIconButtonSize,
} from "./buttonStyles";
import type { ButtonSize, ButtonVariant } from "./types";

export interface ButtonProps
  extends Omit<ButtonHTMLAttributes<HTMLButtonElement>, "ref"> {
  ref?: Ref<HTMLButtonElement>;
  variant?: ButtonVariant;
  size?: ButtonSize;
  iconSrc?: string;
  iconPosition?: "start" | "end";
}

export const Button = ({
  ref,
  variant = "secondary",
  size = "md",
  iconSrc,
  iconPosition = "start",
  type = "button",
  className,
  children,
  ...props
}: ButtonProps) => {
  const iconOnly = isIconButtonSize(size);

  return (
    <button
      ref={ref}
      type={type}
      className={getButtonClassName(variant, size, className)}
      data-icon-only={iconOnly || undefined}
      {...props}
    >
      <ButtonContent
        size={size}
        iconSrc={iconSrc}
        iconPosition={iconPosition}
      >
        {children}
      </ButtonContent>
    </button>
  );
};
