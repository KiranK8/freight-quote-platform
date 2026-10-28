import { Alert, Checkbox, SimpleGrid, Stack, Text, TextInput } from '@mantine/core';
import { Controller, useFormContext } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { ApiError } from '../../api/client';
import { useMe } from '../../api/hooks';
import { setCaptchaSolved } from '../../auth/session';
import type { FormValues } from './model';
import { useFieldError } from './formTools';

export function StepWho() {
  const { t } = useTranslation();
  const { register, control, watch } = useFormContext<FormValues>();
  const error = useFieldError();
  const isGuest = watch('isGuest');
  const me = useMe(!isGuest);
  if (!isGuest) {
    const blocked = me.error instanceof ApiError && me.error.status === 403;
    return (
      <Stack>
        {me.data && (
          <Text data-testid="logged-in">
            {t('request.who.loggedIn', {
              name: me.data.name ?? me.data.user_id,
              customer: me.data.customer_id,
              customerName: me.data.customer_name ?? '',
            })}
          </Text>
        )}
        {blocked && (
          <Alert color="red" role="alert">
            {t('request.who.blocked')}
          </Alert>
        )}
        <TextInput
          label={t('request.who.reference')}
          description={t('common.optional')}
          {...register('customerReference')}
          error={error('customerReference')}
          maw={360}
        />
      </Stack>
    );
  }
  return (
    <Stack>
      <Text>{t('request.who.guestIntro')}</Text>
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        <TextInput
          label={t('request.who.company')}
          {...register('guest.company')}
          error={error('guest.company')}
        />
        <TextInput
          label={t('request.who.name')}
          {...register('guest.name')}
          error={error('guest.name')}
          autoComplete="name"
        />
        <TextInput
          label={t('request.who.email')}
          type="email"
          required
          {...register('guest.email')}
          error={error('guest.email')}
          autoComplete="email"
        />
        <TextInput
          label={t('request.who.phone')}
          type="tel"
          {...register('guest.phone')}
          error={error('guest.phone')}
          autoComplete="tel"
        />
      </SimpleGrid>
      <TextInput
        label={t('request.who.reference')}
        description={t('common.optional')}
        {...register('customerReference')}
        maw={360}
      />
      <Controller
        control={control}
        name="captcha"
        render={({ field }) => (
          <Checkbox
            label={t('request.who.captcha')}
            checked={field.value}
            onChange={(e) => {
              field.onChange(e.currentTarget.checked);
              setCaptchaSolved(e.currentTarget.checked);
            }}
            data-testid="captcha"
          />
        )}
      />
    </Stack>
  );
}
