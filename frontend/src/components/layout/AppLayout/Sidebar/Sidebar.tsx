import { SidebarExpanded } from "./SidebarExpanded";
import { SidebarRail } from "./SidebarRail";
import type { SidebarContentProps } from "./Sidebar.types";
import { useResponsiveNavigationStore } from "@/store/layout";

export const Sidebar = (props: SidebarContentProps) => {
  const layoutMode = useResponsiveNavigationStore(
    (state) => state.layoutMode,
  );
  const isSidebarCollapsed = useResponsiveNavigationStore(
    (state) => state.isSidebarCollapsed,
  );
  const toggleSidebar = useResponsiveNavigationStore(
    (state) => state.toggleSidebar,
  );

  const showRail =
    layoutMode !== "mobile" && isSidebarCollapsed;

  if (showRail) {
    return (
      <SidebarRail
        {...props}
        expandAction={{
          label: "Expand sidebar",
          onToggle: toggleSidebar,
        }}
      />
    );
  }

  return (
    <SidebarExpanded
      {...props}
      collapseAction={
        layoutMode !== "mobile"
          ? {
              label: "Collapse sidebar",
              onToggle: toggleSidebar,
            }
          : undefined
      }
    />
  );
};
