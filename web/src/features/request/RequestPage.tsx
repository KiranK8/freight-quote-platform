import { zodResolver } from '@hookform/resolvers/zod';
import { Button, Group, Stack, Stepper, Text, Title } from '@mantine/core';
import { useEffect, useState } from 'react';
import { FormProvider, useForm, useWatch, type FieldErrors } from 'react-hook-form';
import { useTranslation } from 'react-i18next';
import { useNavigate, useSearchParams } from 'react-router';
import { ApiError } from '../../api/client';
import { errorMessage } from '../../api/errors';
import { useQuoteRequest, useSubmitQuote } from '../../api/hooks';
import { useAuth } from '../../auth/context';
import { setCaptchaSolved } from '../../auth/session';
import { ErrorAlert } from '../../components/ErrorAlert';
import { Loading } from '../../components/Loading';
import { usePageTitle } from '../../components/usePageTitle';
import { apiText } from '../../i18n';
import { clearDraft, loadDraft, saveDraft } from './draft';
import { ErrorSummary, type SummaryItem } from './ErrorSummary';
import { mapApiField } from './fieldMap';
import { asPath, getError } from './formTools';
import {
  defaultValues,
  formSchema,
  RequestIdKeeper,
  fromBody,
  STEP_FIELDS,
  STEPS,
  type FormValues,
  type StepKey,
  toBody,
} from './model';
import { StepGoods } from './StepGoods';
import { StepReview } from './StepReview';
import { StepRoute } from './StepRoute';
import { StepService } from './StepService';
import { StepWho } from './StepWho';

export function RequestPage() {
  const { t, i18n } = useTranslation();
  const { user } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const replaces = params.get('replaces');
  // ?from= pre-fills a new request from an old quote (e.g. expired) without replacing it
  const source = replaces ?? params.get('from');
  const isGuest = user.role === 'GUEST';
  const original = useQuoteRequest(source);
  usePageTitle(replaces ? t('request.changeTitle', { quote: replaces }) : t('request.title'));

  const form = useForm<FormValues>({
    resolver: zodResolver(formSchema),
    defaultValues: source ? defaultValues(isGuest) : loadDraft(defaultValues(isGuest)),
    mode: 'onTouched',
  });
  const [step, setStep] = useState(0);
  const [summary, setSummary] = useState<SummaryItem[]>([]);
  const [failure, setFailure] = useState<unknown>(null);
  // One request id per form session: kept when the same request is sent again after a
  // network error (the API recognises the retry), renewed after the API answered with
  // errors - a corrected request is a new request (decision 111).
  const [requestId] = useState(() => new RequestIdKeeper());
  const submit = useSubmitQuote();

  // "Change request": fill the form from the stored request (customers only).
  useEffect(() => {
    if (original.data) form.reset({ ...fromBody(original.data), isGuest: false });
  }, [original.data, form]);

  // Draft of route and goods (never contact data), not while changing a quote.
  const watched = useWatch({ control: form.control });
  useEffect(() => {
    if (!source) saveDraft(watched as FormValues);
  }, [watched, source]);

  const goTo = (key: StepKey) => {
    setStep(STEPS.indexOf(key));
    window.scrollTo({ top: 0 });
  };

  const focusFirstError = (errors: FieldErrors<FormValues>, names: string[]) => {
    const first = names.find((n) => getError(errors, n));
    if (first) form.setFocus(asPath(first));
  };

  const next = async () => {
    const key = STEPS[step] as StepKey;
    const ok = await form.trigger(STEP_FIELDS[key].map(asPath));
    if (!ok) {
      focusFirstError(form.formState.errors, flatNames(form.getValues(), STEP_FIELDS[key]));
      return;
    }
    setSummary([]);
    setStep((s) => Math.min(s + 1, STEPS.length - 1));
  };

  const onValid = async (values: FormValues) => {
    setFailure(null);
    setSummary([]);
    try {
      const answer = await submit.mutateAsync(toBody(values, requestId.current, replaces));
      clearDraft();
      setCaptchaSolved(false);
      const first = answer.data.options[0]?.quote_number;
      if (!isGuest && first) navigate(`/quotes/${first}`, { state: { submitted: answer.data } });
      else navigate('/request/result', { state: { answer: answer.data } });
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      if (error.status === 422 || error.status === 409) {
        requestId.renew();
        showApiErrors(error);
      } else {
        setFailure(error);
      }
    }
  };

  const showApiErrors = (error: ApiError) => {
    const items: SummaryItem[] = [];
    let firstStep: StepKey | null = null;
    for (const [i, item] of error.errors.entries()) {
      const mapped = mapApiField(item.field);
      const text = apiText(item, i18n.language) || errorMessage(error, t, i18n.language);
      if (mapped.name) form.setError(asPath(mapped.name), { type: 'server', message: text });
      firstStep ??= mapped.step;
      items.push({
        key: `${i}-${item.code}`,
        text,
        onSelect: () => {
          goTo(mapped.step);
          if (mapped.name) setTimeout(() => form.setFocus(asPath(mapped.name as string)), 50);
        },
      });
    }
    if (firstStep) setStep(STEPS.indexOf(firstStep));
    setSummary(items);
  };

  const onInvalid = (errors: FieldErrors<FormValues>) => {
    const items: SummaryItem[] = [];
    for (const key of STEPS) {
      for (const name of flatNames(form.getValues(), STEP_FIELDS[key])) {
        const message = getError(errors, name);
        if (message)
          items.push({
            key: name,
            text: `${t(`request.steps.${key}`)}: ${t(message, { defaultValue: message })}`,
            onSelect: () => {
              goTo(key);
              setTimeout(() => form.setFocus(asPath(name)), 50);
            },
          });
      }
    }
    setSummary(items);
  };

  if (source && original.isLoading) return <Loading />;
  if (source && original.error) return <ErrorAlert error={original.error} />;

  const stepComponents: Record<StepKey, React.ReactNode> = {
    who: <StepWho />,
    route: <StepRoute />,
    goods: <StepGoods />,
    service: <StepService />,
    review: <StepReview goTo={goTo} />,
  };
  const last = step === STEPS.length - 1;
  return (
    <FormProvider {...form}>
      <form noValidate onSubmit={form.handleSubmit(onValid, onInvalid)}>
        <Stack gap="md">
          <Title order={1}>
            {replaces ? t('request.changeTitle', { quote: replaces }) : t('request.title')}
          </Title>
          <ErrorSummary items={summary} />
          {failure !== null && <ErrorAlert error={failure} />}
          <Stepper
            active={step}
            onStepClick={setStep}
            allowNextStepsSelect={false}
            size="sm"
            visibleFrom="sm"
          >
            {STEPS.map((key) => (
              <Stepper.Step key={key} label={t(`request.steps.${key}`)} />
            ))}
          </Stepper>
          <Text hiddenFrom="sm" fw={600} aria-live="polite">
            {t('request.stepOf', { step: step + 1, total: STEPS.length })}:{' '}
            {t(`request.steps.${STEPS[step]}`)}
          </Text>
          <div data-testid={`step-${STEPS[step]}`}>{stepComponents[STEPS[step] as StepKey]}</div>
          <Group justify="space-between">
            <Button
              variant="default"
              onClick={() => setStep((s) => Math.max(s - 1, 0))}
              disabled={step === 0}
            >
              {t('common.back')}
            </Button>
            {last ? (
              <Button
                type="submit"
                loading={submit.isPending}
                disabled={submit.isPending}
                data-testid="submit"
              >
                {submit.isPending ? t('request.sending') : t('request.submit')}
              </Button>
            ) : (
              <Button onClick={() => void next()} data-testid="next">
                {t('common.next')}
              </Button>
            )}
          </Group>
        </Stack>
      </form>
    </FormProvider>
  );
}

/** Field names under the given roots, e.g. "lines" -> lines.0.quantity, lines.0.weight. */
function flatNames(values: FormValues, roots: string[]): string[] {
  const out: string[] = [];
  const walk = (node: unknown, path: string) => {
    if (node !== null && typeof node === 'object') {
      out.push(path);
      for (const [k, v] of Object.entries(node)) walk(v, `${path}.${k}`);
    } else out.push(path);
  };
  for (const root of roots) walk((values as Record<string, unknown>)[root], root);
  return out;
}
