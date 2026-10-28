import { useEffect } from 'react';

/** Sets the browser tab title (also read first by screen readers). */
export function usePageTitle(title: string, company?: string) {
  useEffect(() => {
    document.title = company ? `${title} · ${company}` : title;
  }, [title, company]);
}
