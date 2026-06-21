'use client';

import { useState, type FormEvent, type JSX } from 'react';
import { useRouter } from 'next/navigation';
import { ArrowRight, Search } from 'lucide-react';

import { Button } from '@/components/ui/button';

interface SearchBoxProps {
  initialValue?: string;
  placeholder?: string;
}

export function SearchBox({ initialValue = '', placeholder }: SearchBoxProps): JSX.Element {
  const router = useRouter();
  const [value, setValue] = useState<string>(initialValue);

  function handleSubmit(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    const question = value.trim();
    if (question.length === 0) return;
    router.push(`/query?q=${encodeURIComponent(question)}`);
  }

  return (
    <form onSubmit={handleSubmit} className="flex w-full items-center gap-2">
      <div className="relative flex-1">
        <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground/50" />
        <input
          value={value}
          onChange={(event) => setValue(event.target.value)}
          placeholder={placeholder ?? 'Ask about a US public company...'}
          aria-label="Research question"
          name="question"
          className="flex h-11 w-full rounded-xl border-0 bg-transparent py-2 pl-10 pr-3 text-sm text-foreground outline-none placeholder:text-muted-foreground/60 focus-visible:outline-none"
        />
      </div>
      <Button
        type="submit"
        className="h-9 shrink-0 gap-1.5 rounded-xl px-4 text-sm font-medium shadow-sm"
      >
        Ask
        <ArrowRight className="h-3.5 w-3.5" />
      </Button>
    </form>
  );
}
