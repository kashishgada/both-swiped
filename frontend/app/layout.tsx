import type { Metadata, Viewport } from "next";
import { Nunito } from "next/font/google";
import "./globals.css";
import { TmdbFooter } from "@/components/TmdbFooter";

/*
 * Nunito: rounded, warm, friendly, and it carries the "romantic" tone far more than
 * the default Geist. Exposed as --font-sans, which globals.css uses for body.
 */
const nunito = Nunito({
  variable: "--font-sans",
  subsets: ["latin"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "both-swiped: pick a film together",
  description:
    "Two phones, one deck. Swipe through films together and watch what you both loved.",
};

/* Lock the viewport so the swipe UI behaves like an app, not a zoomable page. */
export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  maximumScale: 1,
  themeColor: "#ffe3ea",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="en" className={`${nunito.variable} h-full`}>
      <body className="flex min-h-full flex-col">
        <div className="flex flex-1 flex-col">{children}</div>
        <TmdbFooter />
      </body>
    </html>
  );
}
