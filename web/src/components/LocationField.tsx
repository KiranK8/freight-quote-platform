import { Combobox, Group, Loader, ScrollArea, Text, TextInput, useCombobox } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { ArrowLeft, ListOrdered, MapPin } from 'lucide-react';
import { forwardRef, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocationPostcodes, useLocationSearch, usePostcode } from '../api/hooks';
import type { LocationOption } from '../api/types';

export interface Location {
  plz: string;
  city: string;
}

const MIN_CHARS = 2;
const DEBOUNCE_MS = 250;
const ALL = 'all:';

const labelOf = (v: Location | null) => (v?.plz ? `${v.plz} ${v.city}`.trim() : '');

/** "Postcode or city" (contract 1.7, decision 132): one combobox for postcode and place in
 *  Germany. Suggestions come from GET /locations/search 250 ms after the last key, from
 *  2 characters; choosing one sets BOTH postcode and place. Text that matches nothing
 *  says "only addresses in Germany"; a value only exists once a suggestion was chosen.
 *  Keyboard: arrows, Enter, Esc (Mantine Combobox, ARIA combobox with a listbox). */
export const LocationField = forwardRef<
  HTMLInputElement,
  {
    label: string;
    value: Location | null;
    onChange: (value: Location | null) => void;
    onBlur?: () => void;
    error?: string;
    required?: boolean;
    testId: string;
  }
>(function LocationField({ label, value, onChange, onBlur, error, required, testId }, ref) {
  const { t, i18n } = useTranslation();
  const combobox = useCombobox({ onDropdownClose: () => combobox.resetSelectedOption() });
  const [text, setText] = useState(labelOf(value));
  const [allOf, setAllOf] = useState<{ city: string; state: string | null; count: number } | null>(
    null,
  );
  const [debounced] = useDebouncedValue(text, DEBOUNCE_MS);
  const typing = text.trim().length >= MIN_CHARS && text !== labelOf(value);
  const search = useLocationSearch(typing ? debounced : '', i18n.language);
  const all = useLocationPostcodes(allOf ? { city: allOf.city, state: allOf.state } : null);

  // a postcode without its place (quick start, an older draft): complete the place
  const lookup = usePostcode(value?.plz && !value.city ? value.plz : '');
  useEffect(() => {
    if (value?.plz && !value.city && lookup.data)
      onChange({ plz: value.plz, city: lookup.data.city });
  }, [value, lookup.data, onChange]);
  // a value set from outside (draft, change request, quick start): show it; a value
  // cleared because the user types keeps the typed text
  useEffect(() => {
    if (value?.plz) setText(labelOf(value));
  }, [value?.plz, value?.city]); // eslint-disable-line react-hooks/exhaustive-deps

  const results: LocationOption[] = allOf
    ? (all.data?.results ?? [])
    : (search.data?.results ?? []);
  const settled = !search.isFetching && debounced === text;
  const none = typing && settled && !allOf && search.data !== undefined && results.length === 0;

  useEffect(() => {
    combobox.selectFirstOption();
  }, [results]); // eslint-disable-line react-hooks/exhaustive-deps

  const choose = (key: string) => {
    if (key.startsWith(ALL)) {
      const r = results[Number(key.slice(ALL.length))];
      if (r) setAllOf({ city: r.place ?? r.city, state: r.state ?? null, count: r.postcode_count });
      return;
    }
    const r = results[Number(key)];
    if (!r) return;
    const chosen = { plz: r.plz, city: r.place ?? r.city };
    onChange(chosen);
    setText(labelOf(chosen));
    setAllOf(null);
    combobox.closeDropdown();
  };

  const options = results.flatMap((r, i) => {
    const row = (
      <Combobox.Option
        value={String(i)}
        key={`${r.plz}-${r.label}`}
        data-testid={`${testId}-option`}
      >
        <Group gap={6} wrap="nowrap" justify="space-between">
          <Group gap={6} wrap="nowrap">
            <MapPin size={14} aria-hidden style={{ flex: 'none' }} />
            <Text size="sm" fw={500}>
              {r.label}
              {r.exonym ? ` (${r.exonym})` : ''}
            </Text>
          </Group>
          <Text size="xs" c="dimmed" ta="right">
            {[r.place ? r.city : null, r.state].filter(Boolean).join(' · ')}
          </Text>
        </Group>
      </Combobox.Option>
    );
    const more =
      !allOf && r.postcode_count > 1 ? (
        <Combobox.Option
          value={`${ALL}${i}`}
          key={`all-${r.plz}-${r.label}`}
          data-testid={`${testId}-show-all`}
        >
          <Group gap={6} wrap="nowrap" pl={20}>
            <ListOrdered size={14} aria-hidden />
            <Text size="xs" c="var(--fq-primary)" fw={500}>
              {t('location.showAll', { count: r.postcode_count, city: r.place ?? r.city })}
            </Text>
          </Group>
        </Combobox.Option>
      ) : null;
    return more ? [row, more] : [row];
  });

  return (
    <Combobox
      store={combobox}
      onOptionSubmit={choose}
      withinPortal={false}
      position="bottom-start"
      middlewares={{ flip: false, shift: true }}
    >
      <Combobox.Target withExpandedAttribute>
        <TextInput
          ref={ref}
          label={label}
          required={required}
          placeholder={t('location.placeholder')}
          value={text}
          role="combobox"
          aria-autocomplete="list"
          autoComplete="off"
          onChange={(e) => {
            const next = e.currentTarget.value;
            setText(next);
            setAllOf(null);
            // the old choice no longer matches the text: nothing is chosen any more
            if (value?.plz && next !== labelOf(value)) onChange(null);
            if (next.trim().length >= MIN_CHARS) combobox.openDropdown();
            else combobox.closeDropdown();
          }}
          onFocus={() => text.trim().length >= MIN_CHARS && typing && combobox.openDropdown()}
          onBlur={() => {
            combobox.closeDropdown();
            onBlur?.();
          }}
          error={error ?? (none ? t('location.none') : undefined)}
          rightSection={search.isFetching || all.isFetching ? <Loader size="xs" /> : null}
          data-testid={`${testId}-location`}
        />
      </Combobox.Target>
      <Combobox.Dropdown
        hidden={(!typing && !allOf) || results.length === 0}
        data-testid={`${testId}-dropdown`}
      >
        {allOf && (
          <Combobox.Header>
            <Group gap={6} justify="space-between" wrap="nowrap">
              <Text size="xs" fw={600}>
                {t('location.allOf', { count: allOf.count, city: allOf.city })}
                {allOf.state ? ` · ${allOf.state}` : ''}
              </Text>
              <Text
                size="xs"
                c="var(--fq-primary)"
                style={{ cursor: 'pointer' }}
                onMouseDown={(e) => {
                  e.preventDefault();
                  setAllOf(null);
                }}
              >
                <ArrowLeft size={12} aria-hidden /> {t('location.back')}
              </Text>
            </Group>
          </Combobox.Header>
        )}
        <Combobox.Options aria-label={label}>
          <ScrollArea.Autosize mah={280} type="auto">
            {options}
          </ScrollArea.Autosize>
        </Combobox.Options>
        {!allOf && search.data && search.data.total > results.length && (
          <Combobox.Footer>
            <Text size="xs" c="dimmed">
              {t('location.more', { shown: results.length, total: search.data.total })}
            </Text>
          </Combobox.Footer>
        )}
      </Combobox.Dropdown>
    </Combobox>
  );
});
