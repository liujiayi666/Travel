import { Button } from "@/components/common/Button";
import sidebarToggleUrl from "../../../../../assets/icons/sidebar-toggle.svg?url";
import { workspaceNavigationId } from "./navigationId";
import styles from "./AppShell.module.css";
import { useResponsiveNavigationStore } from "@/store/layout";

export const ResponsiveNavigationTopBar = () => {
  const layoutMode = useResponsiveNavigationStore(
    (state) => state.layoutMode,
  );
  const isOpen = useResponsiveNavigationStore((state) => state.isOpen);
  const toggle = useResponsiveNavigationStore((state) => state.toggle);

  if (layoutMode !== "mobile") {
    return null;
  }

  return (
    <header className={styles.topBar}>
      <Button
        variant="ghost"
        size="icon-lg"
        iconSrc={sidebarToggleUrl}
        aria-label={isOpen ? "Close navigation" : "Open navigation"}
        aria-expanded={isOpen}
        aria-controls={workspaceNavigationId}
        onClick={toggle}
      />
      <span className={styles.topBarBrand}>
        <span className={styles.topBarMark} aria-hidden="true">
          ✦
        </span>
        Travel Copilot
      </span>
      <span className={styles.topBarSpacer} aria-hidden="true" />
    </header>
  );
};
