import {
  useEffect,
  useRef,
  type MouseEvent as ReactMouseEvent,
  type ReactNode,
  type SyntheticEvent,
} from "react";
import { NavigationContents } from "./NavigationContents";
import { workspaceNavigationId } from "./navigationId";
import styles from "./AppShell.module.css";
import { useResponsiveNavigationStore } from "@/store/layout";

export const MobileNavigationSidebar = ({
  children,
}: {
  children: ReactNode;
}) => {
  const close = useResponsiveNavigationStore((state) => state.close);
  const drawerRef = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    const drawer = drawerRef.current;
    if (!drawer) {
      return;
    }

    drawer.showModal();
    return () => {
      if (drawer.open) {
        drawer.close();
      }
    };
  }, []);

  const handleCancel = (event: SyntheticEvent<HTMLDialogElement>) => {
    event.preventDefault();
    close();
  };

  const handleClick = (event: ReactMouseEvent<HTMLDialogElement>) => {
    if (event.target === event.currentTarget) {
      close();
      return;
    }

    if (
      event.target instanceof Element &&
      event.target.closest("a") !== null
    ) {
      close();
    }
  };

  return (
    <dialog
      ref={drawerRef}
      id={workspaceNavigationId}
      className={styles.drawer}
      aria-label="Workspace navigation"
      onCancel={handleCancel}
      onClick={handleClick}
    >
      <div className={styles.drawerContent}>
        <NavigationContents>{children}</NavigationContents>
      </div>
    </dialog>
  );
};
