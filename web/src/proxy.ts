import { NextResponse, type NextRequest } from "next/server";
import { tokenIsValid } from "@/server/signing";

/** Sends visitors without a login to the login page. Pages and API routes check again. */
export function proxy(request: NextRequest) {
  const token = request.cookies.get("vehicle-watch-session")?.value ?? "";
  const signedIn = tokenIsValid("session", token, process.env.APP_SECRET ?? "");
  const onLogin = request.nextUrl.pathname === "/login";
  if (signedIn && onLogin) return NextResponse.redirect(new URL("/", request.url));
  if (!signedIn && !onLogin) return NextResponse.redirect(new URL("/login", request.url));
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.png$).*)"],
};
