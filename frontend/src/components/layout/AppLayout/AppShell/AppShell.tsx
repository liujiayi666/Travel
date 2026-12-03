import { useEffect, type ReactNode } from "react";
import {
  ResponsiveNavigationSidebar,
} from "./ResponsiveNavigationSidebar";
import { ResponsiveNavigationTopBar } from "./ResponsiveNavigationTopBar";
import styles from "./AppShell.module.css";
import {
  startResponsiveNavigationSync,
  useResponsiveNavigationStore,
} from "@/store/layout";

interface AppShellProps {
  sidebar: ReactNode;
  children: ReactNode;
}

export const AppShell = ({ sidebar, children }: AppShellProps) => {
  useEffect(() => startResponsiveNavigationSync(), []);
  const layoutMode = useResponsiveNavigationStore(
    (state) => state.layoutMode,
  );
  const isSidebarCollapsed = useResponsiveNavigationStore(
    (state) => state.isSidebarCollapsed,
  );
  const navigationMode =
    layoutMode === "mobile"
      ? "mobile"
      : isSidebarCollapsed
        ? "rail"
        : "expanded";

  return (
    <div className={styles.appShell} data-navigation={navigationMode}>
      <a className={styles.skipLink} href="#main-content">
        Skip to main content
      </a>

      <ResponsiveNavigationSidebar>{sidebar}</ResponsiveNavigationSidebar>

      <div className={styles.contentColumn}>
        <ResponsiveNavigationTopBar />
        <main id="main-content" className={styles.content} tabIndex={-1}>
          {children}
        </main>
      </div>
    </div>
  );
};
