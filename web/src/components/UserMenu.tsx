import Link from "next/link";

import { currentSession } from "@/lib/auth";

export async function UserMenu() {
  const session = await currentSession();
  if (!session?.uid) {
    return (
      <Link href="/signin" className="text-sm underline">
        Sign in
      </Link>
    );
  }
  return (
    <span className="flex items-center gap-3 text-sm">
      <Link href={`/writers/${session.uid}`}>{session.user?.name}</Link>
      <Link href="/settings" className="opacity-70">
        Settings
      </Link>
      <Link href="/api/auth/signout" className="opacity-70">
        Sign out
      </Link>
    </span>
  );
}
