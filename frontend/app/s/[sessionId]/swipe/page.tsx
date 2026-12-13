import { Suspense } from "react";
import { SwipeScreen } from "@/components/SwipeScreen";

/*
 * SwipeScreen reads the share link's query (?u=&name=&from=) via useSearchParams,
 * which Next 16 requires to sit inside a <Suspense> boundary. The fallback shows
 * while the client reads the URL.
 */
export default function SwipePage() {
  return (
    <Suspense
      fallback={
        <main className="flex flex-1 items-center justify-center text-ink-soft">
          Loading…
        </main>
      }
    >
      <SwipeScreen />
    </Suspense>
  );
}
