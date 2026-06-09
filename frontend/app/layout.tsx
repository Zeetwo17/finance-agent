import type { Metadata } from 'next';
import type { JSX, ReactNode } from 'react';
import Link from 'next/link';
import { Inter } from 'next/font/google';
import { CandlestickChart } from 'lucide-react';

import './globals.css';

const inter = Inter({ subsets: ['latin'] });

export const metadata: Metadata = {
  title: 'Financial Research Agent',
  description:
    'Ask questions about US public companies, answered from SEC filings with verified citations.',
};

export default function RootLayout({ children }: { children: ReactNode }): JSX.Element {
  return (
    <html lang="en">
      <body className={`${inter.className} flex min-h-screen flex-col`}>
        <header className="sticky top-0 z-40 border-b bg-background/95 backdrop-blur supports-[backdrop-filter]:bg-background/75">
          <div className="mx-auto flex h-14 w-full max-w-6xl items-center justify-between px-4">
            <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight">
              <CandlestickChart className="h-5 w-5" />
              Financial Research Agent
            </Link>
            <nav className="flex items-center gap-5 text-sm font-medium">
              <Link
                href="/"
                className="text-muted-foreground transition-colors hover:text-foreground"
              >
                Ask
              </Link>
              <Link
                href="/eval"
                className="text-muted-foreground transition-colors hover:text-foreground"
              >
                Eval
              </Link>
            </nav>
          </div>
        </header>
        <main className="mx-auto w-full max-w-6xl flex-1 px-4 py-8">{children}</main>
        <footer className="border-t py-4">
          <p className="mx-auto max-w-6xl px-4 text-xs text-muted-foreground">
            Answers are generated from SEC filings with citation verification. Not investment
            advice.
          </p>
        </footer>
      </body>
    </html>
  );
}
