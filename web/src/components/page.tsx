import type { ComponentProps, ReactNode } from "react";
import { cn } from "@/lib/utils";

/** The space at the bottom keeps the end of a page free of the chat box in the corner. */
export function Page({ className, ...props }: ComponentProps<"div">) {
  return (
    <div className="@container animate-appear">
      <div className={cn("flex min-h-svh flex-col gap-6 px-8 pt-7 pb-28", className)} {...props} />
    </div>
  );
}

export function PageHeader({
  title,
  description,
  children,
}: {
  title: string;
  description?: ReactNode;
  children?: ReactNode;
}) {
  return (
    <header className="flex min-h-12 items-start justify-between gap-6">
      <div className="flex shrink-0 flex-col gap-1">
        <h1 className="text-2xl leading-8 font-semibold">{title}</h1>
        {description && <p className="text-sm text-muted-foreground">{description}</p>}
      </div>
      {children && <div className="flex h-8 shrink-0 items-center gap-2">{children}</div>}
    </header>
  );
}

export function Panel({
  title,
  action,
  className,
  children,
  ...props
}: ComponentProps<"section"> & { title?: string; action?: ReactNode }) {
  return (
    <section
      className={cn("flex min-w-0 flex-col overflow-hidden rounded-lg border bg-card", className)}
      {...props}
    >
      {title && (
        <div className="flex h-12 shrink-0 items-center justify-between gap-4 border-b px-4">
          <h2 className="text-base font-semibold">{title}</h2>
          {action}
        </div>
      )}
      {children}
    </section>
  );
}
