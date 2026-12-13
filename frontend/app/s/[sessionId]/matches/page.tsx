import { Suspense } from "react";
import { MatchesScreen } from "@/components/MatchesScreen";

/* MatchesScreen reads ?u= via useSearchParams, so it sits inside <Suspense>. */
export default function MatchesPage() {
  return (
    <Suspense
      fallback={
        <main className="flex flex-1 items-center justify-center text-ink-soft">
          Loading…
        </main>
      }
    >
      <MatchesScreen />
    </Suspense>
  );
}
