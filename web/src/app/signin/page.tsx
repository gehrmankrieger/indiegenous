import type { Metadata } from "next";
import { Suspense } from "react";

import { DevSignIn } from "@/components/DevSignIn";
import { devLogin, localPath, siteUrl, STEAM_RETURN_PATH } from "@/lib/auth";
import { steamLoginUrl } from "@/lib/steam";

export const metadata: Metadata = { title: "Sign in" };

const ERRORS: Record<string, string> = {
  CredentialsSignin: "Signing in through Steam didn't go through. Please try again.",
};

function first(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

async function SignInOptions({ searchParams }: { searchParams: PageProps<"/signin">["searchParams"] }) {
  const params = await searchParams;
  const next = localPath(first(params.next) ?? first(params.callbackUrl));
  const error = first(params.error);
  const returnTo = `${siteUrl()}${STEAM_RETURN_PATH}?${new URLSearchParams({ next })}`;
  return (
    <>
      {error && (
        <p role="alert" className="mb-5 rounded-lg border border-skip/40 bg-skip/10 p-3 text-sm">
          {ERRORS[error] ?? "Something went wrong while signing in. Please try again."}
        </p>
      )}
      <a href={steamLoginUrl(returnTo, siteUrl())} className="inline-block rounded transition hover:brightness-110">
        {/* Steam asks sites to use its own button; it is a fixed-size image on Steam's CDN. */}
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src="https://community.akamai.steamstatic.com/public/images/signinthroughsteam/sits_01.png"
          alt="Sign in through Steam"
          width={180}
          height={35}
        />
      </a>
      <p className="mt-5 text-sm leading-relaxed text-muted">
        You sign in on Steam&apos;s own page; this site never sees your password. It keeps your
        Steam ID, your public Steam name and avatar.
      </p>
      {devLogin && <DevSignIn next={next} />}
    </>
  );
}

export default function SignInPage(props: PageProps<"/signin">) {
  return (
    <section className="mx-auto mt-6 max-w-md">
      <div className="card p-8">
        <p className="kicker">Writers and voters</p>
        <h1 className="mb-5 mt-1 font-display text-4xl font-extrabold uppercase tracking-tight">Sign in</h1>
        <Suspense fallback={<div className="h-9 w-44 animate-pulse rounded bg-raised" />}>
          <SignInOptions searchParams={props.searchParams} />
        </Suspense>
      </div>
    </section>
  );
}
