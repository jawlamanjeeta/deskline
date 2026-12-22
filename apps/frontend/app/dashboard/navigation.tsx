"use client";

import { ArrowUpRight, AudioLines, BookOpen, CalendarDays, ChartNoAxesCombined, LayoutDashboard, Menu, MessagesSquare, Mic, Settings, SlidersHorizontal, X } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef } from "react";
import styles from "./shell.module.css";

const groups = [
  { label: "Workspace", links: [
    { href: "/dashboard", label: "Overview", icon: LayoutDashboard },
    { href: "/dashboard/appointments", label: "Appointments", icon: CalendarDays },
    { href: "/dashboard/conversations", label: "Conversations", icon: MessagesSquare },
    { href: "/dashboard/analytics", label: "Analytics", icon: ChartNoAxesCombined },
  ] },
  { label: "Receptionist", links: [
    { href: "/dashboard/playground", label: "Voice playground", icon: Mic },
    { href: "/dashboard/knowledge", label: "Knowledge base", icon: BookOpen },
    { href: "/dashboard/agent-settings", label: "Agent settings", icon: SlidersHorizontal },
  ] },
  { label: "Administration", links: [
    { href: "/dashboard/settings", label: "Business settings", icon: Settings },
  ] },
];

export function WorkspaceLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();

  return (
    <nav aria-label="Workspace navigation" className={styles.navigation}>
      {groups.map(({ label, links }) => (
        <div key={label} className={styles.group}>
          <p>{label}</p>
          <ul aria-label={label}>
            {links.map(({ href, label: title, icon: Icon }) => {
              const active = pathname === href || (href !== "/dashboard" && pathname.startsWith(`${href}/`));
              return (
                <li key={href}>
                  <Link href={href} aria-current={active ? (pathname === href ? "page" : "location") : undefined} onNavigate={onNavigate}>
                    <Icon size={17} aria-hidden="true" /> {title}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
      <Link href="/demo" className={styles.publicDemo} onNavigate={onNavigate}>
        <AudioLines size={17} aria-hidden="true" /> Public voice demo <ArrowUpRight size={15} aria-hidden="true" />
      </Link>
    </nav>
  );
}

export function MobileNavigation() {
  const dialog = useRef<HTMLDialogElement>(null);
  const menuButton = useRef<HTMLButtonElement>(null);
  const pathname = usePathname();
  useEffect(() => { dialog.current?.close(); }, [pathname]);
  useEffect(() => {
    const desktop = window.matchMedia("(min-width: 761px)");
    const closeOnDesktop = (event: MediaQueryListEvent) => { if (event.matches) dialog.current?.close(); };
    desktop.addEventListener("change", closeOnDesktop);
    return () => desktop.removeEventListener("change", closeOnDesktop);
  }, []);

  return (
    <div className={styles.mobileNav}>
      <button ref={menuButton} type="button" className={styles.menuButton} aria-label="Open navigation" aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}>
        <Menu size={21} aria-hidden="true" />
      </button>
      <dialog ref={dialog} className={styles.drawer} aria-labelledby="mobile-workspace-title" onClose={() => menuButton.current?.focus()}>
        <header className={styles.drawerHeader}>
          <h2 id="mobile-workspace-title" className={styles.brand}><span><AudioLines size={20} aria-hidden="true" /></span>Deskline</h2>
          <button type="button" className={styles.menuButton} aria-label="Close navigation" onClick={() => dialog.current?.close()}>
            <X size={20} aria-hidden="true" />
          </button>
        </header>
        <WorkspaceLinks onNavigate={() => dialog.current?.close()} />
      </dialog>
    </div>
  );
}
