import type { ComponentPropsWithoutRef } from "react";
import styles from "./Icon.module.css";

export type IconSize = "sm" | "md" | "lg";

interface IconProps
  extends Omit<ComponentPropsWithoutRef<"span">, "children"> {
  src: string;
  size?: IconSize;
}

export const Icon = ({
  src,
  size = "md",
  className,
  style,
  "aria-hidden": ariaHidden = true,
  ...props
}: IconProps) => {
  const iconUrl = `url("${src}")`;
  const iconSize = `var(--icon-size-${size})`;

  return (
    <span
      {...props}
      className={`${styles.icon} ${className ?? ""}`}
      aria-hidden={ariaHidden}
      style={{
        ...style,
        width: iconSize,
        height: iconSize,
        maskImage: iconUrl,
        WebkitMaskImage: iconUrl,
      }}
    />
  );
};
