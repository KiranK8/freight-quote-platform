// Error texts for the screen. Texts the API sends (German and English) are used first;
// the website's own texts cover network problems and status codes without a body.
import type { TFunction } from 'i18next';
import { apiText } from '../i18n';
import { ApiError } from './client';
import type { ErrorItem } from './types';

export function errorMessage(error: unknown, t: TFunction, language: string): string {
  if (!(error instanceof ApiError)) return t('errors.unknown');
  switch (error.status) {
    case 0:
      return t('errors.network');
    case 429:
      return t('errors.rateLimited', { seconds: error.retryAfter ?? 60 });
    case 409:
      return firstText(error.errors, language) || t('errors.conflict');
    case 401:
      return t('errors.unauthorized');
    case 403:
      return firstText(error.errors, language) || t('errors.forbidden');
    case 404:
      return firstText(error.errors, language) || t('errors.notFound');
    case 500:
      return t('errors.server');
    case 502:
    case 503:
    case 504:
      return t('errors.unavailable');
    default:
      return firstText(error.errors, language) || t('errors.unknown');
  }
}

function firstText(errors: ErrorItem[], language: string): string {
  const item = errors[0];
  return item && (item.message_de || item.message_en) ? apiText(item, language) : '';
}
