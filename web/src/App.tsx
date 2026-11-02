import './styles/mantine.css';
import '@mantine/dates/styles.css';
import '@mantine/notifications/styles.css';
import '@fontsource/inter/latin-400.css';
import '@fontsource/inter/latin-500.css';
import '@fontsource/inter/latin-600.css';
import '@fontsource/inter/latin-700.css';
import './styles/tokens.css';
import './styles/global.css';
import './i18n';
import 'dayjs/locale/de';
import 'dayjs/locale/en-gb';
import { MantineProvider, mergeThemeOverrides } from '@mantine/core';
import { DatesProvider } from '@mantine/dates';
import { Notifications } from '@mantine/notifications';
import { QueryClientProvider } from '@tanstack/react-query';
import { useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { RouterProvider } from 'react-router';
import { companyQuery, formOptionsQuery } from './api/hooks';
import { makeQueryClient } from './api/queryClient';
import { AuthProvider } from './auth/AuthProvider';
import { createRouter } from './routes/router';
import { cssVariables, theme } from './theme';

export function App() {
  const [queryClient] = useState(() => {
    const client = makeQueryClient();
    // public reference data loads while the login is still being checked
    void client.prefetchQuery(companyQuery);
    void client.prefetchQuery(formOptionsQuery);
    return client;
  });
  const [router] = useState(createRouter);
  const { t, i18n } = useTranslation();
  // close buttons of toasts need a name in the page language (screen readers)
  const themed = useMemo(
    () =>
      mergeThemeOverrides(theme, {
        components: {
          Notification: { defaultProps: { closeButtonProps: { 'aria-label': t('common.close') } } },
        },
      }),
    [t],
  );
  // texts the API writes in the page language (price lines) are loaded again
  useEffect(() => {
    const reload = () => void queryClient.invalidateQueries();
    i18n.on('languageChanged', reload);
    return () => i18n.off('languageChanged', reload);
  }, [i18n, queryClient]);
  return (
    <MantineProvider theme={themed} cssVariablesResolver={cssVariables}>
      <DatesProvider
        settings={{ locale: i18n.language.startsWith('en') ? 'en-gb' : 'de', firstDayOfWeek: 1 }}
      >
        <QueryClientProvider client={queryClient}>
          <AuthProvider>
            <Notifications position="top-right" />
            <RouterProvider router={router} />
          </AuthProvider>
        </QueryClientProvider>
      </DatesProvider>
    </MantineProvider>
  );
}
