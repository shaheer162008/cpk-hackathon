import type { Metadata } from "next";
import Image from "next/image";
import { LoginForm } from "./login-form";

export const metadata: Metadata = { title: "Sign in" };

export default function LoginPage() {
  return (
    <main className="flex min-h-svh animate-appear flex-col items-center justify-between bg-sidebar px-8 py-10">
      <span aria-hidden />
      <div className="flex w-full max-w-sm flex-col items-center gap-9">
        <div className="flex flex-col items-center gap-5 text-center">
          <Image
            src="/emblem.png"
            alt=""
            width={269}
            height={308}
            priority
            className="h-24 w-auto"
          />
          <div className="flex flex-col gap-1.5">
            <h1 className="text-2xl font-medium tracking-tight">Sign in to Vehicle Watch</h1>
            <p className="text-sm text-muted-foreground">Every vehicle on the road, on record.</p>
          </div>
        </div>
        <LoginForm />
      </div>
      <p className="text-xs text-muted-foreground">For authorised operators only</p>
    </main>
  );
}
