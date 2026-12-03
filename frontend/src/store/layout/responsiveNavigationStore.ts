import { create } from "zustand";

const mobileNavigationQuery = "(max-width: 767px)";
const desktopNavigationQuery = "(min-width: 1200px)";

export type NavigationLayoutMode = "mobile" | "compact" | "desktop";

interface ResponsiveNavigationState {
  layoutMode: NavigationLayoutMode;
  isOpen: boolean;
  isSidebarCollapsed: boolean;
  setLayoutMode: (layoutMode: NavigationLayoutMode) => void;
  close: () => void;
  toggle: () => void;
  toggleSidebar: () => void;
}

const getLayoutMode = (): NavigationLayoutMode => {
  if (typeof window === "undefined") {
    return "desktop";
  }
  if (window.matchMedia(mobileNavigationQuery).matches) {
    return "mobile";
  }
  if (window.matchMedia(desktopNavigationQuery).matches) {
    return "desktop";
  }
  return "compact";
};

const initialLayoutMode = getLayoutMode();

export const useResponsiveNavigationStore = create<ResponsiveNavigationState>(
  (set) => ({
    layoutMode: initialLayoutMode,
    isOpen: false,
    isSidebarCollapsed: initialLayoutMode !== "desktop",
    setLayoutMode: (layoutMode) => {
      set((state) => ({
        layoutMode,
        isOpen: layoutMode === "mobile" ? state.isOpen : false,
        isSidebarCollapsed:
          state.layoutMode === layoutMode
            ? state.isSidebarCollapsed
            : layoutMode !== "desktop",
      }));
    },
    close: () => set({ isOpen: false }),
    toggle: () => set((state) => ({ isOpen: !state.isOpen })),
    toggleSidebar: () =>
      set((state) => ({
        isSidebarCollapsed: !state.isSidebarCollapsed,
      })),
  }),
);

export function startResponsiveNavigationSync() {
  if (typeof window === "undefined") {
    return () => undefined;
  }

  const mobileQuery = window.matchMedia(mobileNavigationQuery);
  const desktopQuery = window.matchMedia(desktopNavigationQuery);
  const sync = () => {
    useResponsiveNavigationStore
      .getState()
      .setLayoutMode(getLayoutMode());
  };

  sync();
  mobileQuery.addEventListener("change", sync);
  desktopQuery.addEventListener("change", sync);

  return () => {
    mobileQuery.removeEventListener("change", sync);
    desktopQuery.removeEventListener("change", sync);
    useResponsiveNavigationStore.getState().close();
  };
}
