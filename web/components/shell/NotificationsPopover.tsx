"use client";

import * as React from "react";
import Link from "next/link";
import { Bell, CheckCheck, CircleAlert, Info } from "lucide-react";
import { Popover } from "@/components/ui/Popover";
import { Button } from "@/components/ui/Button";
import { useMarkNotificationsRead, useNotifications } from "@/lib/queries";
import { formatRelativeTime } from "@/lib/format";
import { cn } from "@/lib/cn";

export function NotificationsPopover({ enabled }: { enabled: boolean }) {
  const [open, setOpen] = React.useState(false);
  const { data } = useNotifications(enabled);
  const markRead = useMarkNotificationsRead();

  const notifications = data?.notifications ?? [];
  const unread = data?.unread ?? 0;

  // SPEC section 24: "needs you" first, then "updates".
  const needsYou = notifications.filter((n) => n.needs_you);
  const updates = notifications.filter((n) => !n.needs_you);
  const unreadIds = notifications.filter((n) => !n.read).map((n) => n.id);

  const handleMarkAll = () => {
    if (unreadIds.length > 0) {
      markRead.mutate(unreadIds);
    }
  };

  return (
    <Popover
      open={open}
      onOpenChange={setOpen}
      align="end"
      className="w-[min(380px,calc(100vw-24px))] p-0 overflow-hidden"
      trigger={
        <button
          type="button"
          aria-label={unread > 0 ? `Notifications, ${unread > 9 ? "9+" : unread} unread` : "Notifications"}
          className="vouch-pressable relative inline-flex h-11 w-11 items-center justify-center rounded-lg text-ink-soft hover:bg-surface-subtle hover:text-ink cursor-pointer"
        >
          <Bell className="h-5 w-5" aria-hidden="true" />
          {unread > 0 ? (
            <span aria-hidden="true" className="tabular-nums absolute top-1.5 right-1.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-warn px-1 text-[0.6875rem] font-semibold leading-none text-on-fill">
              {unread > 9 ? "9+" : unread}
            </span>
          ) : null}
        </button>
      }
    >
      <div className="flex items-center justify-between gap-3 border-b border-edge px-4 py-3">
        <span className="type-small font-semibold text-ink">Notifications</span>
        {unreadIds.length > 0 ? (
          <Button
            variant="ghost"
            size="sm"
            className="min-h-8 px-2 text-[0.8125rem]"
            loading={markRead.isPending}
            onClick={handleMarkAll}
          >
            <CheckCheck className="h-3.5 w-3.5" aria-hidden="true" />
            Mark all read
          </Button>
        ) : null}
      </div>

      {!enabled ? (
        <div className="p-4 type-small text-ink-soft">
          Sign in to see approvals and job updates.
        </div>
      ) : notifications.length === 0 ? (
        <div className="p-4 type-small text-ink-soft">
          Nothing needs your attention right now.
        </div>
      ) : (
        <div className="max-h-[70vh] overflow-y-auto divide-y divide-edge">
          {needsYou.length > 0 ? (
            <div className="p-2">
              <p className="px-2.5 py-1.5 type-caption font-medium text-warn-deep">
                Needs you
              </p>
              <ul className="flex flex-col gap-1">
                {needsYou.map((item) => (
                  <li key={item.id}>
                    <Link
                      href={item.link}
                      onClick={() => {
                        if (!item.read) markRead.mutate([item.id]);
                        setOpen(false);
                      }}
                      className={cn(
                        "flex items-start gap-2.5 rounded-lg px-2.5 py-2.5 transition-colors duration-150 hover:bg-surface-subtle",
                        !item.read && "bg-warn-tint/70"
                      )}
                    >
                      <CircleAlert className="h-4 w-4 shrink-0 text-warn mt-0.5" aria-hidden="true" />
                      <div className="min-w-0 flex-1">
                        <p className="type-small text-ink">{item.message}</p>
                        <p className="type-caption text-ink-soft mt-1 tabular-nums">
                          {formatRelativeTime(item.created_at)}
                        </p>
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}

          {updates.length > 0 ? (
            <div className="p-2">
              <p className="px-2.5 py-1.5 type-caption font-medium text-ink-soft">
                Updates
              </p>
              <ul className="flex flex-col gap-1">
                {updates.map((item) => (
                  <li key={item.id}>
                    <Link
                      href={item.link}
                      onClick={() => {
                        if (!item.read) markRead.mutate([item.id]);
                        setOpen(false);
                      }}
                      className={cn(
                        "flex items-start gap-2.5 rounded-lg px-2.5 py-2.5 transition-colors duration-150 hover:bg-surface-subtle",
                        !item.read && "bg-accent-tint/50"
                      )}
                    >
                      <Info className="h-4 w-4 shrink-0 text-accent-text mt-0.5" aria-hidden="true" />
                      <div className="min-w-0 flex-1">
                        <p className="type-small text-ink">{item.message}</p>
                        <p className="type-caption text-ink-soft mt-1 tabular-nums">
                          {formatRelativeTime(item.created_at)}
                        </p>
                      </div>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      )}
    </Popover>
  );
}
