"use client";

import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import useSWR from "swr";
import {
  ChartColumnIcon,
  FlagIcon,
  LayoutDashboardIcon,
  ListIcon,
  LogOutIcon,
  MessageSquareTextIcon,
  PanelLeftIcon,
  PresentationIcon,
  SettingsIcon,
  VideoIcon,
  type LucideIcon,
} from "lucide-react";
import { logout } from "@/app/login/actions";
import { STATE_NAMES, StatusDot } from "@/components/status-dot";
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarHeader,
  SidebarMenu,
  SidebarMenuBadge,
  SidebarMenuButton,
  SidebarMenuItem,
  useSidebar,
} from "@/components/ui/sidebar";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { useLive } from "@/features/live/live-provider";
import type { ServiceState } from "@/lib/types";
import { cn } from "@/lib/utils";

const PAGES: { href: string; name: string; icon: LucideIcon }[] = [
  { href: "/", name: "Dashboard", icon: LayoutDashboardIcon },
  { href: "/live", name: "Live Camera", icon: VideoIcon },
  { href: "/detections", name: "Detections", icon: ListIcon },
  { href: "/search", name: "AI Search", icon: MessageSquareTextIcon },
  { href: "/flag", name: "Find & Flag", icon: FlagIcon },
  { href: "/analytics", name: "Analytics", icon: ChartColumnIcon },
  { href: "/presentation", name: "Presentation", icon: PresentationIcon },
  { href: "/settings", name: "Settings", icon: SettingsIcon },
];

export function AppSidebar({ email, searchReady }: { email: string; searchReady: boolean }) {
  const path = usePathname();
  const { alerts } = useLive();
  return (
    <Sidebar collapsible="icon">
      <SidebarHeader className="p-2 pt-3">
        <Brand />
      </SidebarHeader>
      <SidebarContent className="pt-3">
        <SidebarGroup className="p-2">
          <SidebarMenu className="gap-1">
            {PAGES.map(({ href, name, icon: Icon }) => (
              <SidebarMenuItem key={href}>
                <SidebarMenuButton
                  isActive={href === "/" ? path === "/" : path.startsWith(href)}
                  tooltip={name}
                  render={<Link href={href} />}
                  className="h-9 gap-3"
                >
                  <Icon />
                  <span>{name}</span>
                </SidebarMenuButton>
                {href === "/flag" && alerts.length > 0 && (
                  <SidebarMenuBadge className="top-2 bg-destructive text-white!">
                    {alerts.length}
                  </SidebarMenuBadge>
                )}
              </SidebarMenuItem>
            ))}
          </SidebarMenu>
        </SidebarGroup>
      </SidebarContent>
      <SidebarFooter className="gap-3 p-2 pb-4">
        <Services searchReady={searchReady} />
        <div className="border-t border-sidebar-border pt-3">
          <SidebarMenu>
            <SidebarMenuItem>
              <form action={logout}>
                <SidebarMenuButton
                  type="submit"
                  tooltip={`Log out ${email}`}
                  className="h-10 gap-3"
                >
                  <LogOutIcon />
                  <span className="flex min-w-0 flex-col leading-tight">
                    <span className="truncate text-xs text-sidebar-foreground/70">{email}</span>
                    <span className="text-foreground">Log out</span>
                  </span>
                </SidebarMenuButton>
              </form>
            </SidebarMenuItem>
          </SidebarMenu>
        </div>
      </SidebarFooter>
    </Sidebar>
  );
}

function Brand() {
  const { open, toggleSidebar } = useSidebar();
  return (
    <div className="relative flex h-12 items-center">
      <Link
        href="/"
        aria-label="Vehicle Watch"
        tabIndex={open ? 0 : -1}
        className={cn(
          "flex items-center gap-2.5 overflow-hidden pl-1 transition-opacity duration-300 ease-out",
          !open && "pointer-events-none opacity-0",
        )}
      >
        <Image
          src="/emblem.png"
          alt=""
          width={269}
          height={308}
          priority
          className="h-11 w-auto shrink-0"
        />
        <span className="text-base font-semibold whitespace-nowrap text-foreground">
          Vehicle Watch
        </span>
      </Link>
      <button
        type="button"
        onClick={toggleSidebar}
        aria-label={open ? "Collapse the sidebar" : "Expand the sidebar"}
        className="group/toggle absolute right-0 flex size-8 items-center justify-center rounded-md outline-none hover:bg-sidebar-accent hover:text-foreground focus-visible:ring-2 focus-visible:ring-sidebar-ring"
      >
        {!open && (
          <Image
            src="/emblem.png"
            alt=""
            width={269}
            height={308}
            className="h-8 w-auto group-hover/toggle:hidden group-focus-visible/toggle:hidden"
          />
        )}
        <PanelLeftIcon
          className={cn(
            "size-4",
            !open && "hidden group-hover/toggle:block group-focus-visible/toggle:block",
          )}
        />
      </button>
    </div>
  );
}

/** One dot for each model or agent, so the operator sees at once what is working. */
function Services({ searchReady }: { searchReady: boolean }) {
  const { open } = useSidebar();
  const { connected, status } = useLive();
  const { data } = useSWR<{ state: ServiceState; detail: string | null }>(
    searchReady ? "/api/search" : null,
    (path: string) => fetch(path).then((answer) => answer.json()),
    { refreshInterval: 30_000 },
  );
  const off: ServiceState = "off";
  const waiting = "Starts with the pipeline";
  const detection = status?.detection ?? off;
  const plates = status?.plates ?? off;
  const services: { name: string; state: ServiceState; detail?: string | null }[] = [
    {
      name: "Live connection",
      state: connected ? "running" : "starting",
      detail: connected
        ? "New vehicles and alerts arrive by themselves"
        : "The pipeline service does not answer. Trying again",
    },
    {
      name: "Vehicle detection",
      state: detection,
      detail: detection === "error" ? status?.detail : detection === off ? waiting : status?.device,
    },
    {
      name: "Plate reading",
      state: plates,
      detail: plates === "error" ? status?.detail : plates === off ? waiting : null,
    },
    {
      name: "Vehicle details AI",
      state: status?.details ?? off,
      detail: status?.details_detail,
    },
    {
      name: "Search AI",
      state: data?.state ?? "off",
      detail: searchReady ? data?.detail : "Add OPEN_ROUTER to .env",
    },
  ];
  return (
    <ul className="flex flex-col gap-0.5" aria-label="System status">
      {services.map(({ name, state, detail }) => (
        <li key={name}>
          <Tooltip>
            <TooltipTrigger
              render={<div />}
              className="flex h-7 items-center gap-3 overflow-hidden rounded-md px-3 text-xs transition-colors duration-200 hover:bg-sidebar-accent"
            >
              <StatusDot state={state} />
              <span
                className={cn(
                  "flex flex-1 justify-between gap-2 whitespace-nowrap transition-opacity duration-300 ease-out",
                  !open && "opacity-0",
                )}
              >
                {name}
                <span className="text-sidebar-foreground/60">{STATE_NAMES[state]}</span>
              </span>
            </TooltipTrigger>
            <TooltipContent side="right" className="max-w-64 flex-col items-start gap-0.5 py-2">
              <span className="font-medium">
                {name}: {STATE_NAMES[state].toLowerCase()}
              </span>
              {detail && <span className="text-white/75">{detail}</span>}
            </TooltipContent>
          </Tooltip>
        </li>
      ))}
    </ul>
  );
}
