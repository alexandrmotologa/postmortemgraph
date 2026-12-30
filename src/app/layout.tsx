import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Source_Serif_4 } from "next/font/google";
import { ErrorBoundary } from "@/components/ErrorBoundary";
import { NavBar } from "@/components/NavBar";
import "./globals.css";

const sourceSerif = Source_Serif_4({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-source-serif",
  display: "swap",
});

const inter = Inter({
  subsets: ["latin"],
  weight: ["400", "500", "600", "700"],
  variable: "--font-inter",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  weight: ["400", "500", "600"],
  variable: "--font-jetbrains-mono",
  display: "swap",
});

export const metadata: Metadata = {
  title: "postmortemgraph | Blameless Postmortem & 5-Whys Studio",
  description:
    "Normalize mixed incident timelines to UTC, compute MTTD/MTTM/MTTR, verify 5-Whys causal claims against real logs, scan blame language, and export A4 postmortem reports.",
  openGraph: {
    title: "postmortemgraph | Blameless Postmortem & 5-Whys Studio",
    description:
      "Evidence-grounded blameless postmortem agent with UTC timeline normalization, MTTD/MTTM/MTTR metrics, blame-language scanner, and A4/Markdown export.",
    type: "website",
    siteName: "postmortemgraph",
  },
  twitter: {
    card: "summary",
    title: "postmortemgraph | Blameless Postmortem & 5-Whys Studio",
    description:
      "Normalize mixed incident timelines to UTC, verify 5-Whys causal claims, rewrite blame language, and export A4 postmortems.",
  },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="en"
      className={`${sourceSerif.variable} ${inter.variable} ${jetbrainsMono.variable}`}
    >
      <body className="font-sans antialiased bg-paper text-ink min-h-screen flex flex-col">
        <NavBar />
        <main className="flex-1 w-full min-w-0">
          <ErrorBoundary>{children}</ErrorBoundary>
        </main>
        <footer className="no-print border-t border-rule bg-paper mt-14">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 py-5 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 text-xs text-stone">
            <span>postmortemgraph: evidence-grounded blameless postmortem studio</span>
            <span className="font-mono tabular-nums">UTC normalized, deterministic parity</span>
          </div>
        </footer>
      </body>
    </html>
  );
}
