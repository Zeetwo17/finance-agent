import type { JSX } from 'react';
import Link from 'next/link';
import {
  ArrowRight,
  FileSearch,
  Quote,
  Search,
  ShieldCheck,
  Sparkles,
  TrendingUp,
} from 'lucide-react';

import { SearchBox } from '@/components/SearchBox';

const EXAMPLE_QUESTIONS: { question: string; ticker: string; color: string }[] = [
  {
    question: "What were NVIDIA's data center revenues in its latest fiscal year?",
    ticker: 'NVDA',
    color: 'from-green-500/10 to-emerald-500/5',
  },
  {
    question: "What risk factors did Apple highlight in its most recent 10-K?",
    ticker: 'AAPL',
    color: 'from-blue-500/10 to-indigo-500/5',
  },
  {
    question: "How did Microsoft's cloud revenue change year over year?",
    ticker: 'MSFT',
    color: 'from-violet-500/10 to-purple-500/5',
  },
  {
    question: 'What did Tesla say about supply chain constraints in recent filings?',
    ticker: 'TSLA',
    color: 'from-red-500/10 to-rose-500/5',
  },
];

const FEATURES: { icon: JSX.Element; title: string; text: string; gradient: string }[] = [
  {
    icon: <FileSearch className="h-5 w-5" />,
    title: 'Grounded in filings',
    text: 'Every answer is retrieved from real 10-K, 10-Q, and 8-K filings on SEC EDGAR.',
    gradient: 'from-blue-500/20 to-cyan-500/20',
  },
  {
    icon: <Quote className="h-5 w-5" />,
    title: 'Inline citations',
    text: 'Claims carry chunk-level citations you can open and read in full.',
    gradient: 'from-violet-500/20 to-purple-500/20',
  },
  {
    icon: <ShieldCheck className="h-5 w-5" />,
    title: 'Verified claims',
    text: 'A second model checks each citation actually supports the claim it backs.',
    gradient: 'from-emerald-500/20 to-green-500/20',
  },
];

const TICKERS = ['AAPL', 'MSFT', 'NVDA', 'TSLA', 'AMZN', 'GOOGL', 'META'];

export default function HomePage(): JSX.Element {
  return (
    <div className="mx-auto flex max-w-4xl flex-col items-center gap-16 py-8">
      {/* ——— Hero Section ——— */}
      <section className="relative flex flex-col items-center gap-6 text-center">
        {/* Decorative gradient orbs */}
        <div className="pointer-events-none absolute -top-24 left-1/2 -translate-x-1/2">
          <div className="h-[300px] w-[600px] rounded-full bg-gradient-to-br from-primary/[0.07] via-blue-500/[0.05] to-violet-500/[0.07] blur-3xl" />
        </div>

        <div className="relative flex flex-col items-center gap-5">
          {/* Badge */}
          <div className="inline-flex items-center gap-2 rounded-full border border-border/60 bg-muted/50 px-4 py-1.5 text-xs font-medium text-muted-foreground shadow-sm backdrop-blur-sm">
            <Sparkles className="h-3.5 w-3.5 text-primary" />
            AI-Powered SEC Filing Research
          </div>

          <h1 className="max-w-2xl text-4xl font-bold tracking-tight sm:text-5xl lg:text-[3.5rem] lg:leading-[1.1]">
            Research US public companies{' '}
            <span className="bg-gradient-to-r from-primary via-primary/80 to-primary/60 bg-clip-text text-transparent">
              from primary sources
            </span>
          </h1>

          <p className="max-w-xl text-balance text-base leading-relaxed text-muted-foreground sm:text-lg">
            An agent that reads SEC filings, answers your question, and proves every claim
            with a verified citation back to the exact passage.
          </p>
        </div>

        {/* Ticker tape */}
        <div className="flex items-center gap-2">
          {TICKERS.map((t) => (
            <span
              key={t}
              className="rounded-md border border-border/40 bg-muted/40 px-2.5 py-1 font-mono text-[0.7rem] font-semibold tracking-wider text-muted-foreground/70 transition-colors hover:border-primary/30 hover:text-primary/80"
            >
              {t}
            </span>
          ))}
        </div>
      </section>

      {/* ——— Search Section ——— */}
      <section className="w-full max-w-2xl">
        <div className="group relative rounded-2xl border border-border/50 bg-card p-1.5 shadow-lg shadow-primary/[0.03] ring-1 ring-border/20 transition-shadow hover:shadow-xl hover:shadow-primary/[0.05]">
          <div className="absolute -inset-0.5 -z-10 rounded-2xl bg-gradient-to-r from-primary/10 via-transparent to-primary/10 opacity-0 blur transition-opacity group-hover:opacity-100" />
          <SearchBox placeholder="Ask anything about a US public company..." />
        </div>
      </section>

      {/* ——— Example Questions ——— */}
      <section className="w-full">
        <div className="mb-4 flex items-center justify-center gap-2">
          <Search className="h-3.5 w-3.5 text-muted-foreground/60" />
          <p className="text-sm font-medium text-muted-foreground">Try one of these</p>
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          {EXAMPLE_QUESTIONS.map(({ question, ticker, color }) => (
            <Link
              key={question}
              href={`/query?q=${encodeURIComponent(question)}`}
              className={`group relative flex items-start gap-3 overflow-hidden rounded-xl border border-border/40 bg-gradient-to-br ${color} p-4 transition-all hover:border-primary/30 hover:shadow-md hover:shadow-primary/[0.04]`}
            >
              <span className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border/40 bg-background font-mono text-[0.65rem] font-bold text-muted-foreground shadow-sm transition-colors group-hover:border-primary/30 group-hover:text-primary">
                {ticker}
              </span>
              <span className="flex-1 text-sm leading-relaxed text-foreground/80 transition-colors group-hover:text-foreground">
                {question}
              </span>
              <ArrowRight className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground/40 transition-all group-hover:translate-x-0.5 group-hover:text-primary/60" />
            </Link>
          ))}
        </div>
      </section>

      {/* ——— Features ——— */}
      <section className="w-full">
        <div className="mb-6 flex flex-col items-center gap-2 text-center">
          <h2 className="text-lg font-semibold tracking-tight">How it works</h2>
          <p className="max-w-md text-sm text-muted-foreground">
            Three layers of intelligence between your question and a trustworthy answer.
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          {FEATURES.map((feature, i) => (
            <div
              key={feature.title}
              className="group relative flex flex-col gap-3 overflow-hidden rounded-xl border border-border/40 bg-card p-5 transition-all hover:border-border/60 hover:shadow-lg hover:shadow-primary/[0.03]"
            >
              {/* Step number */}
              <span className="absolute right-3 top-3 font-mono text-[4rem] font-black leading-none text-muted/30">
                {i + 1}
              </span>
              {/* Icon */}
              <div
                className={`flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br ${feature.gradient} text-primary transition-transform group-hover:scale-110`}
              >
                {feature.icon}
              </div>
              <h3 className="text-sm font-semibold">{feature.title}</h3>
              <p className="relative z-10 text-sm leading-relaxed text-muted-foreground">
                {feature.text}
              </p>
            </div>
          ))}
        </div>
      </section>

      {/* ——— Bottom CTA ——— */}
      <section className="flex flex-col items-center gap-3 text-center">
        <div className="flex items-center gap-2 text-muted-foreground">
          <TrendingUp className="h-4 w-4" />
          <span className="text-sm font-medium">Built for serious financial research</span>
        </div>
        <p className="max-w-md text-xs text-muted-foreground/60">
          Powered by RAG with hybrid semantic + keyword retrieval, citation verification,
          and real SEC EDGAR data.
        </p>
      </section>
    </div>
  );
}
