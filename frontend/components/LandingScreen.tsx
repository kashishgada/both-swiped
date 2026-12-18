import Link from "next/link";
import type { ReactNode } from "react";

/*
 * The public landing page at "/". Pure intro: the hook, how it works, who built
 * it, and a CTA into the setup flow at "/new". No client state, so it stays a
 * server component.
 */
export function LandingScreen() {
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col justify-center gap-10 px-6 py-12">
      <header className="text-center">
        <h1 className="text-4xl font-extrabold tracking-tight">
          both<span className="text-rose">·</span>swiped
        </h1>
        <p className="mt-3 text-lg text-ink-soft">
          Stop arguing about what to watch. Swipe together, and the films you
          <span className="font-semibold text-ink"> both </span>
          like become matches.
        </p>
      </header>

      <section className="flex flex-col gap-3">
        <Step n={1} title="Set it up">
          Add both your names and pick languages, genres, or a keyword like
          zombie, heist, or time travel.
        </Step>
        <Step n={2} title="Swipe apart, together">
          Send your partner the link. You each swipe the same deck on your own
          phone, with no peeking at what the other picks.
        </Step>
        <Step n={3} title="Match and watch">
          A film you both swipe right on becomes a match. That is the one you
          watch tonight.
        </Step>
      </section>

      <Link
        href="/new"
        className="rounded-full bg-rose px-6 py-4 text-center text-lg font-extrabold text-white shadow-lg shadow-rose/30 transition active:scale-95"
      >
        Start a pick →
      </Link>

      <footer className="text-center text-sm text-ink-soft">
        Built by{" "}
        <a
          href="https://kashishgada.me"
          target="_blank"
          rel="noopener noreferrer"
          className="font-semibold text-rose-deep underline"
        >
          Kashish
        </a>{" "}
        ·{" "}
        <a
          href="https://github.com/kashishgada/both-swiped"
          target="_blank"
          rel="noopener noreferrer"
          className="font-semibold text-rose-deep underline"
        >
          Source on GitHub
        </a>
      </footer>
    </main>
  );
}

function Step({
  n,
  title,
  children,
}: {
  n: number;
  title: string;
  children: ReactNode;
}) {
  return (
    <div className="flex items-start gap-4 rounded-2xl bg-surface/70 p-4 shadow-sm">
      <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-rose text-base font-extrabold text-white">
        {n}
      </div>
      <div>
        <h2 className="font-bold text-ink">{title}</h2>
        <p className="mt-0.5 text-sm text-ink-soft">{children}</p>
      </div>
    </div>
  );
}
