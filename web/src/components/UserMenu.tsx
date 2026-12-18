import Link from "next/link";

import { Avatar } from "@/components/Art";
import { currentSession } from "@/lib/auth";

export async function UserMenu() {
  const session = await currentSession();
  if (!session?.uid) {
    return (
      <Link href="/signin" className="btn btn-ghost">
        Sign in
      </Link>
    );
  }
  const name = session.user?.name ?? "Me";
  return (
    <span className="flex items-center gap-3 text-sm">
      <Link href={`/writers/${session.uid}`} className="flex items-center gap-2 font-medium hover:text-accent" title="My profile">
        <Avatar src={session.user?.image ?? null} name={name} size={30} />
        <span className="hidden max-w-32 truncate md:inline">{name}</span>
      </Link>
      <Link href="/settings" className="hidden text-muted hover:text-fg sm:inline">
        Settings
      </Link>
      <Link href="/api/auth/signout" className="text-muted hover:text-fg">
        Sign out
      </Link>
    </span>
  );
}
