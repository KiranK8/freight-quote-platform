import { Alert, Anchor, List } from '@mantine/core';
import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';

export interface SummaryItem {
  key: string;
  text: string;
  onSelect?: () => void;
}

/** All errors at the top of the form; it takes the focus so screen readers read it
 *  (WCAG 3.3.1); each entry jumps to its field. */
export function ErrorSummary({ items }: { items: SummaryItem[] }) {
  const { t } = useTranslation();
  const ref = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (items.length) ref.current?.focus();
  }, [items]);
  if (!items.length) return null;
  return (
    <Alert
      ref={ref}
      tabIndex={-1}
      color="red"
      role="alert"
      title={t('errors.title')}
      data-testid="error-summary"
    >
      {t('errors.count', { count: items.length })}
      <List size="sm" mt="xs">
        {items.map((item) => (
          <List.Item key={item.key}>
            {item.onSelect ? (
              <Anchor
                component="button"
                type="button"
                size="sm"
                c="red.9"
                underline="always"
                onClick={item.onSelect}
              >
                {item.text}
              </Anchor>
            ) : (
              item.text
            )}
          </List.Item>
        ))}
      </List>
    </Alert>
  );
}
