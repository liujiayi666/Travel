import type { NavigationItem } from "./Sidebar.types";
import composeIconUrl from "../../../../../assets/icons/compose.svg?url";

export const navigation: readonly NavigationItem[] = [
  {
    id: "new chat",
    iconSrc: composeIconUrl,
    label: "New Chat",
    href: "/chat",
  },
];
