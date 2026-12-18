import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";
import { Loading } from "@/components/Loading";

import { DeleteAccount } from "@/components/DeleteAccount";
import { SettingsForm } from "@/components/SettingsForm";
import { api, type Me } from "@/lib/api";
import { currentUserId } from "@/lib/auth";

export const metadata: Metadata = { title: "Settings" };

async function Settings() {
  const uid = await currentUserId();
  if (!uid) {
    return (
      <Link href="/signin?next=/settings" className="underline">
        Sign in
      </Link>
    );
  }
  const me = await api<Me>("/me", { userId: uid });
  return (
    <>
      <SettingsForm editorOn={me.editor_on} industry={me.industry} />
      <DeleteAccount />
    </>
  );
}

export default function SettingsPage() {
  return (
    <>
      <h1 className="mb-4 text-2xl font-bold">Settings</h1>
      <Suspense fallback={<Loading />}>
        <Settings />
      </Suspense>
    </>
  );
}
