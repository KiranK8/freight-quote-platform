import { useFormContext, type FieldErrors, type FieldValues, type Path } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import type { FormValues } from './model';

/** Error of a field: a rule key ("errors.required") is translated, an API text is shown
 *  as it is. */
export function useFieldError() {
  const { formState } = useFormContext<FormValues>();
  const { t } = useTranslation();
  return (name: string): string | undefined => {
    const message = getError(formState.errors, name);
    return message ? t(message, { defaultValue: message }) : undefined;
  };
}

export function getError<T extends FieldValues>(
  errors: FieldErrors<T>,
  name: string,
): string | undefined {
  let node: unknown = errors;
  for (const part of name.split('.')) {
    if (node === null || typeof node !== 'object') return undefined;
    node = (node as Record<string, unknown>)[part];
  }
  const message = (node as { message?: unknown } | undefined)?.message;
  return typeof message === 'string' && message ? message : undefined;
}

export const asPath = (name: string) => name as Path<FormValues>;
