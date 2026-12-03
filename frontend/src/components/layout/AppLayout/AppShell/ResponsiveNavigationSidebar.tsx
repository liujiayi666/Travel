import type { ReactNode } from "react";
import { MobileNavigationSidebar } from "./MobileNavigationSidebar";
import { NavigationContents } from "./NavigationContents";
import { workspaceNavigationId } from "./navigationId";
import styles from "./AppShell.module.css";
import { useResponsiveNavigationStore } from "@/store/layout";

export const ResponsiveNavigationSidebar = ({
  children,
}: {
  children: ReactNode;
}) => {
  const layoutMode = useResponsiveNavigationStore(
    (state) => state.layoutMode,
  );
  const isOpen = useResponsiveNavigationStore((state) => state.isOpen);
  const isSidebarCollapsed = useResponsiveNavigationStore(
    (state) => state.isSidebarCollapsed,
  );

  if (layoutMode === "mobile") {
    return isOpen ? (
      <MobileNavigationSidebar>{children}</MobileNavigationSidebar>
    ) : null;
  }

  return (
    <aside
      id={workspaceNavigationId}
      className={`${styles.sidebar} ${
        isSidebarCollapsed ? styles.sidebarRail : ""
      }`}
      aria-label="Workspace"
    >
      <NavigationContents>{children}</NavigationContents>
    </aside>
  );
};
