import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { DeleteAccount } from "@/components/DeleteAccount";
import { Loading } from "@/components/Loading";
import { SettingsForm } from "@/components/SettingsForm";
import { api, type Me } from "@/lib/api";
import { currentUserId } from "@/lib/auth";

export const metadata: Metadata = { title: "Settings" };

async function Settings() {
  const uid = await currentUserId();
  if (!uid) {
    return (
      <div className="card flex flex-wrap items-center justify-between gap-4 p-6">
        <p className="text-muted">Sign in to change your settings.</p>
        <Link href="/signin?next=/settings" className="btn btn-primary">
          Sign in
        </Link>
      </div>
    );
  }
  const me = await api<Me>("/me", { userId: uid });
  return (
    <div className="space-y-8">
      <div className="card p-6">
        <SettingsForm editorOn={me.editor_on} industry={me.industry} />
      </div>
      <DeleteAccount />
    </div>
  );
}

export default function SettingsPage() {
  return (
    <div className="mx-auto max-w-2xl">
      <h1 className="mb-8 font-display text-5xl font-extrabold uppercase tracking-tight">Settings</h1>
      <Suspense fallback={<Loading />}>
        <Settings />
      </Suspense>
    </div>
  );
}
