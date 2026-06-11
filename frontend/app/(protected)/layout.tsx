"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/hooks/useAuth";

function LoadingDots() {
  return (
    <span className="inline-flex gap-1" aria-hidden="true">
      {[0, 1, 2].map((i) => (
        <span key={i} className="h-2 w-2 animate-bounce rounded-full bg-[#769FCD]" style={{ animationDelay: `${i * 120}ms` }} />
      ))}
    </span>
  );
}

export default function ProtectedLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const { session, loading } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (!loading && !session) {
      router.replace("/login");
    }
  }, [session, loading, router]);

  if (loading) {
    return (
      <div className="app-canvas flex min-h-screen items-center justify-center">
        <div className="panel flex flex-col items-center gap-4 px-8 py-7 text-center">
          <span className="brand-mark">bd</span>
          <LoadingDots />
          <span className="text-sm font-bold text-[#253237]/64">Loading workspace</span>
        </div>
      </div>
    );
  }

  if (!session) return null;

  return <>{children}</>;
}
