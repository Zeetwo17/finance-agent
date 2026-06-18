import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

/** Merge Tailwind class names, resolving conflicts (shadcn convention). */
export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

/**
 * Normalize a citation marker to a stable key usable in DOM ids and for
 * matching inline `[chunk:N]` markers against citation events whose `marker`
 * field may or may not include the surrounding brackets.
 */
export function markerKey(marker: string): string {
  return marker.toLowerCase().replace(/[^a-z0-9]/g, '');
}
