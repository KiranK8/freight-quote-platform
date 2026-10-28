import { NativeSelect } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';
import { useAuth } from './context';
import { DEV_USERS } from './session';

/** Only in development (VITE_APP_ENV=dev): choose who you are. */
export function DevUserSwitcher() {
  const { user, isDev, switchUser } = useAuth();
  const navigate = useNavigate();
  const { t } = useTranslation();
  if (!isDev) return null;
  return (
    <NativeSelect
      size="xs"
      aria-label={t('dev.user')}
      value={user.id}
      data={DEV_USERS.map((u) => ({ value: u.id, label: u.label }))}
      onChange={(event) => {
        switchUser(event.currentTarget.value);
        navigate('/');
      }}
      data-testid="dev-user"
    />
  );
}
