import { cookies } from "next/headers";
import { redirect } from "next/navigation";
import { SidebarProvider } from "@/components/ui/sidebar";
import { Toaster } from "@/components/ui/toast";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AlertRail } from "@/features/alerts/alert-rail";
import { LiveProvider } from "@/features/live/live-provider";
import { ChatBox } from "@/features/search/chat-box";
import { SearchProvider } from "@/features/search/search-provider";
import { AppSidebar } from "@/features/shell/app-sidebar";
import { env } from "@/server/env";
import { isSignedIn } from "@/server/session";

export default async function AppLayout({ children }: LayoutProps<"/">) {
  if (!(await isSignedIn())) redirect("/login");
  const open = (await cookies()).get("sidebar_state")?.value !== "false";
  const { EMAIL, OPEN_ROUTER } = env();
  return (
    <TooltipProvider delay={200}>
      <Toaster>
        <LiveProvider>
          <SidebarProvider defaultOpen={open}>
            <AppSidebar email={EMAIL} searchReady={OPEN_ROUTER !== ""} />
            <SearchProvider>
              <main className="min-w-0 flex-1">
                {children}
                <ChatBox />
              </main>
            </SearchProvider>
            <AlertRail />
          </SidebarProvider>
        </LiveProvider>
      </Toaster>
    </TooltipProvider>
  );
}
