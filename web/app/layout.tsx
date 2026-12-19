import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "TrialLens",
  description:
    "Ask questions of public clinical trial records with cited answers.",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <main>
          <header className="site">
            <h1>TrialLens</h1>
            <nav>
              <Link href="/">Ask</Link>
              <Link href="/evals">Evals</Link>
            </nav>
          </header>
          {children}
        </main>
      </body>
    </html>
  );
}