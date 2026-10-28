import '@mantine/core/styles.css';
import '@mantine/dates/styles.css';
import '@mantine/notifications/styles.css';
import './styles/global.css';
import './i18n';
import 'dayjs/locale/de';
import 'dayjs/locale/en-gb';
import { createTheme, type CSSVariablesResolver, MantineProvider } from '@mantine/core';
import { DatesProvider } from '@mantine/dates';
import { Notifications } from '@mantine/notifications';
import { QueryClientProvider } from '@tanstack/react-query';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { RouterProvider } from 'react-router';
import { makeQueryClient } from './api/queryClient';
import { AuthProvider } from './auth/AuthProvider';
import { createRouter } from './routes/router';

const theme = createTheme({
  primaryColor: 'blue',
  // darker shade than Mantine's default for 4.5:1 text contrast on white (WCAG AA)
  primaryShade: 8,
  fontFamily: 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif',
});

// Mantine's "dimmed" grey (#868e96, 3.3:1) and error red (#fa5252, 3.3:1) are too light for
// text on white; WCAG AA needs 4.5:1. #5c636a and #c92a2a have about 6:1.
const cssVariables: CSSVariablesResolver = () => ({
  variables: {},
  light: { '--mantine-color-dimmed': '#5c636a', '--mantine-color-error': '#c92a2a' },
  dark: {},
});

export function App() {
  const [queryClient] = useState(makeQueryClient);
  const [router] = useState(createRouter);
  const { i18n } = useTranslation();
  // texts the API writes in the page language (price lines) are loaded again
  useEffect(() => {
    const reload = () => void queryClient.invalidateQueries();
    i18n.on('languageChanged', reload);
    return () => i18n.off('languageChanged', reload);
  }, [i18n, queryClient]);
  return (
    <MantineProvider theme={theme} cssVariablesResolver={cssVariables}>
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
