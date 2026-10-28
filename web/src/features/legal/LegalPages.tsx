import { Alert, List, Stack, Text, Title } from '@mantine/core';
import { useTranslation } from 'react-i18next';
import { useCompany, useTerms } from '../../api/hooks';
import { usePageTitle } from '../../components/usePageTitle';

/** Placeholders until legal provides the texts (decision 115): company data comes from
 *  the API (config/company.yaml), nothing is written into the website. */
function Placeholder() {
  const { t } = useTranslation();
  return (
    <Alert color="yellow" data-testid="legal-placeholder">
      {t('legal.placeholder')}
    </Alert>
  );
}

export function ImpressumPage() {
  const { t } = useTranslation();
  const company = useCompany().data;
  usePageTitle(t('legal.impressum'));
  return (
    <Stack>
      <Title order={1}>{t('legal.impressum')}</Title>
      <Placeholder />
      {company && (
        <Stack gap={4}>
          <Text fw={600}>{company.name}</Text>
          <Text>{company.street}</Text>
          <Text>
            {company.plz} {company.city}
          </Text>
          {company.managing_director && (
            <Text>
              {t('legal.represented')}: {company.managing_director}
            </Text>
          )}
          {company.register_no && (
            <Text>
              {t('legal.register')}: {company.register_court} {company.register_no}
            </Text>
          )}
          {company.vat_id && (
            <Text>
              {t('legal.vatId')}: {company.vat_id}
            </Text>
          )}
          <Text>
            {t('legal.contact')}: {company.phone} · {company.email}
          </Text>
        </Stack>
      )}
    </Stack>
  );
}

export function DatenschutzPage() {
  const { t } = useTranslation();
  const company = useCompany().data;
  usePageTitle(t('legal.privacy'));
  return (
    <Stack>
      <Title order={1}>{t('legal.privacy')}</Title>
      <Placeholder />
      <Text>{t('legal.noTracking')}</Text>
      {company && (
        <Text>
          {company.name}, {company.street}, {company.plz} {company.city} · {company.email}
        </Text>
      )}
    </Stack>
  );
}

export function AgbPage() {
  const { t, i18n } = useTranslation();
  const terms = useTerms(i18n.language.startsWith('en') ? 'en' : 'de').data;
  usePageTitle(t('legal.terms'));
  return (
    <Stack>
      <Title order={1}>{t('legal.terms')}</Title>
      <Placeholder />
      <Title order={2} size="h4">
        {t('legal.quoteTerms')}
      </Title>
      <List type="ordered">
        {(terms?.terms ?? []).map((term) => (
          <List.Item key={term.no}>{term.text}</List.Item>
        ))}
      </List>
    </Stack>
  );
}
