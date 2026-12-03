import {
  Button,
  ButtonLink,
} from "@/components/common/Button";
import { AccountMenu } from "./AccountMenu";
import { RecentChatsFlyout } from "./RecentChatsFlyout";
import type {
  SidebarContentProps,
  SidebarToggleAction,
} from "./Sidebar.types";
import sidebarToggleUrl from "../../../../../assets/icons/sidebar-toggle.svg?url";
import styles from "./Sidebar.module.css";
import scrollbarStyles from "@/shared/styles/scrollbar.module.css";

interface SidebarRailProps extends SidebarContentProps {
  expandAction: SidebarToggleAction;
}

export const SidebarRail = ({
  navigation,
  activeNavigationId,
  recentChats,
  activeChatId,
  account,
  accountMenuItems,
  expandAction,
}: SidebarRailProps) => (
  <div className={`${styles.sidebar} ${styles.rail}`}>
    <div
      className={`${styles.body} ${styles.railBody} ${scrollbarStyles.scrollbar}`}
    >
      <Button
        variant="ghost"
        size="icon-lg"
        iconSrc={sidebarToggleUrl}
        aria-label={expandAction.label}
        title={expandAction.label}
        onClick={expandAction.onToggle}
      />

      <nav aria-label="Workspace navigation">
        <div className={styles.railList}>
          {navigation.map((item) => {
            const isActive = item.id === activeNavigationId;
            return (
              <ButtonLink
                variant="ghost"
                size="icon-lg"
                iconSrc={item.iconSrc}
                key={item.id}
                to={item.href}
                state={isActive ? "selected" : "default"}
                aria-label={item.label}
                aria-current={isActive ? "page" : undefined}
                title={item.label}
              />
            );
          })}
        </div>
      </nav>

      <div className={styles.railDivider} aria-hidden="true" />
      <RecentChatsFlyout
        recentChats={recentChats}
        activeChatId={activeChatId}
      />
    </div>

    <div className={styles.accountArea}>
      <AccountMenu
        account={account}
        items={accountMenuItems}
        variant="icon"
      />
    </div>
  </div>
);
