import { Button } from "@/components/common/Button";
import { workspaceNavigationId } from "@/components/layout/AppLayout/AppShell/navigationId";
import { useResponsiveNavigationStore } from "@/store/layout";
import sidebarToggleUrl from "../../../assets/icons/sidebar-toggle.svg?url";

export const MobileNavigationToggle = () => {
  const layoutMode = useResponsiveNavigationStore(
    (state) => state.layoutMode,
  );
  const isNavigationOpen = useResponsiveNavigationStore(
    (state) => state.isOpen,
  );
  const toggleNavigation = useResponsiveNavigationStore(
    (state) => state.toggle,
  );

  if (layoutMode !== "mobile") {
    return null;
  }

  return (
    <Button
      variant="ghost"
      size="icon-lg"
      iconSrc={sidebarToggleUrl}
      aria-label={
        isNavigationOpen
          ? "Close navigation"
          : "Open navigation"
      }
      aria-expanded={isNavigationOpen}
      aria-controls={workspaceNavigationId}
      title="Navigation"
      onClick={toggleNavigation}
    />
  );
};
