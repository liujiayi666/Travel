import type { ReactNode } from "react";
import {
  Button,
  type ButtonSize,
  type ButtonVariant,
} from "@/components/common/Button";
import {
  autoUpdate,
  flip,
  FloatingFocusManager,
  FloatingOverlay,
  FloatingPortal,
  offset as offsetMiddleware,
  shift,
  size as sizeMiddleware,
  useClick,
  useDismiss,
  useFloating,
  useInteractions,
  useRole,
} from "@floating-ui/react";
import styles from "./Flyout.module.css";
import scrollbarStyles from "@/shared/styles/scrollbar.module.css";
import type {
  FlyoutPadding,
  FlyoutPlacement,
  FlyoutSize,
} from "./types";

const sizeClassNames: Record<FlyoutSize, string> = {
  sm: styles.sizeSm,
  md: styles.sizeMd,
  lg: styles.sizeLg,
};

const paddingClassNames: Record<FlyoutPadding, string> = {
  none: styles.paddingNone,
  sm: styles.paddingSm,
  md: styles.paddingMd,
  lg: styles.paddingLg,
};

interface FlyoutProps {
  id: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  triggerIconSrc: string;
  triggerLabel: string;
  triggerVariant?: ButtonVariant;
  triggerSize?: ButtonSize;
  triggerState?: "default" | "selected";
  placement?: FlyoutPlacement;
  ariaLabel: string;
  children: ReactNode;
  className?: string;
  size?: FlyoutSize;
  padding?: FlyoutPadding;
  maxHeight?: number;
  gap?: number;
  viewportPadding?: number;
}

export const Flyout = ({
  id,
  open,
  onOpenChange,
  triggerIconSrc,
  triggerLabel,
  triggerVariant = "ghost",
  triggerSize = "icon-lg",
  triggerState = "default",
  placement = "bottom",
  ariaLabel,
  children,
  className,
  size = "md",
  padding = "md",
  maxHeight = 560,
  gap = 8,
  viewportPadding = 12,
}: FlyoutProps) => {
  const { refs, context, floatingStyles } = useFloating({
    open,
    onOpenChange,
    placement,
    strategy: "fixed",
    middleware: [
      offsetMiddleware(gap),
      flip({ padding: viewportPadding }),
      shift({ padding: viewportPadding }),
      sizeMiddleware({
        apply({ availableHeight, elements }) {
          elements.floating.style.maxHeight = `${Math.min(
            availableHeight,
            maxHeight,
          )}px`;
        },
      }),
    ],
    whileElementsMounted: autoUpdate,
  });
  const { setFloating, setReference } = refs;
  const click = useClick(context);
  const dismiss = useDismiss(context, {
    escapeKey: true,
    outsidePress: true,
  });
  const role = useRole(context, { role: "dialog" });
  const { getReferenceProps, getFloatingProps } = useInteractions([
    click,
    dismiss,
    role,
  ]);
  const isTriggerActive = open || triggerState === "selected";

  return (
    <>
      <Button
        ref={setReference}
        variant={triggerVariant}
        size={triggerSize}
        iconSrc={triggerIconSrc}
        aria-label={triggerLabel}
        aria-controls={id}
        aria-haspopup="dialog"
        data-active={isTriggerActive ? "true" : undefined}
        title={triggerLabel}
        {...getReferenceProps()}
      />

      {open && (
        <FloatingPortal>
          <FloatingOverlay lockScroll style={{ background: "transparent" }} />
          <FloatingFocusManager
            context={context}
            modal
            initialFocus={0}
            visuallyHiddenDismiss="Close flyout"
          >
            <div
              ref={setFloating}
              id={id}
              className={[
                styles.flyout,
                sizeClassNames[size],
                paddingClassNames[padding],
                scrollbarStyles.scrollbar,
                className,
              ]
                .filter(Boolean)
                .join(" ")}
              style={floatingStyles}
              aria-modal="true"
              aria-label={ariaLabel}
              tabIndex={-1}
              {...getFloatingProps()}
            >
              {children}
            </div>
          </FloatingFocusManager>
        </FloatingPortal>
      )}
    </>
  );
};
