import { Link } from "react-router";
import {
  Button,
  ButtonLink,
} from "@/components/common/Button";
import { AccountMenu } from "./AccountMenu";
import type {
  SidebarContentProps,
  SidebarToggleAction,
} from "./Sidebar.types";
import sidebarToggleUrl from "../../../../../assets/icons/sidebar-toggle.svg?url";
import styles from "./Sidebar.module.css";
import scrollbarStyles from "@/shared/styles/scrollbar.module.css";

interface SidebarExpandedProps extends SidebarContentProps {
  collapseAction?: SidebarToggleAction;
}

export const SidebarExpanded = ({
  navigation,
  activeNavigationId,
  recentChats,
  activeChatId,
  account,
  accountMenuItems,
  collapseAction,
}: SidebarExpandedProps) => (
  <div className={styles.sidebar} data-sidebar="expanded">
    <div className={styles.body}>
      <div className={styles.brandRow} data-sidebar-header="true">
        <div className={styles.brand}>
          <span className={styles.brandMark} aria-hidden="true">
            ✦
          </span>
          <span>Travel Copilot</span>
        </div>
        {collapseAction && (
          <Button
            variant="ghost"
            size="icon-lg"
            iconSrc={sidebarToggleUrl}
            aria-label={collapseAction.label}
            title={collapseAction.label}
            onClick={collapseAction.onToggle}
          />
        )}
      </div>

      <nav aria-label="Workspace navigation" data-sidebar-workspace="true">
        <p className={styles.sectionLabel}>Workspace</p>
        <div className={styles.navList}>
          {navigation.map((item) => {
            const isActive = item.id === activeNavigationId;
            return (
              <ButtonLink
                className={styles.navLink}
                variant="ghost"
                size="lg"
                iconSrc={item.iconSrc}
                key={item.id}
                to={item.href}
                state={isActive ? "selected" : "default"}
                aria-current={isActive ? "page" : undefined}
              >
                {item.label}
              </ButtonLink>
            );
          })}
        </div>
      </nav>

      <section className={styles.recent} aria-labelledby="recent-chats-label">
        <p id="recent-chats-label" className={styles.sectionLabel}>
          Recent chats
        </p>
        <div
          className={`${styles.recentScroll} ${scrollbarStyles.scrollbar}`}
          data-sidebar-scroll="recent-chats"
        >
          {recentChats.status === "loading" ? (
            <p className={styles.recentState} role="status">
              Loading recent chats…
            </p>
          ) : recentChats.status === "error" ? (
            <p
              className={`${styles.recentState} ${styles.recentError}`}
              role="alert"
            >
              Could not load recent chats.
            </p>
          ) : recentChats.chats.length === 0 ? (
            <p className={styles.recentState}>{recentChats.emptyMessage}</p>
          ) : (
            <nav aria-labelledby="recent-chats-label">
              <div className={styles.navList}>
                {recentChats.chats.map((chat) => {
                  const isActive = chat.id === activeChatId;
                  return (
                    <Link
                      className={
                        isActive ? styles.activeChat : styles.chatItem
                      }
                      key={chat.id}
                      to={chat.href}
                      title={chat.label}
                      aria-current={isActive ? "page" : undefined}
                    >
                      {chat.label}
                    </Link>
                  );
                })}
              </div>
            </nav>
          )}
        </div>
      </section>
    </div>

    <div className={styles.accountArea}>
      <AccountMenu account={account} items={accountMenuItems} />
    </div>
  </div>
);
