import { useEffect } from 'react';
import { useCompany } from '../api/hooks';

/** Sets the browser tab title "<page> · <company>" (also read first by screen readers). */
export function usePageTitle(title: string) {
  const company = useCompany().data?.name;
  useEffect(() => {
    document.title = company ? `${title} · ${company}` : title;
  }, [title, company]);
}
