// Every fixed text key used in the code exists in German and English (a missing key would
// show its name, e.g. "common.next", on the page).
import { describe, expect, it } from 'vitest';
import { de } from './de';
import { en } from './en';

const sources = import.meta.glob(['../**/*.ts', '../**/*.tsx', '!../**/*.test.*'], {
  query: '?raw',
  import: 'default',
  eager: true,
}) as Record<string, string>;

function has(tree: unknown, key: string): boolean {
  let node: unknown = tree;
  const parts = key.split('.');
  for (const [i, part] of parts.entries()) {
    if (node === null || typeof node !== 'object') return false;
    const record = node as Record<string, unknown>;
    if (part in record) node = record[part];
    // plural forms: key_one / key_other
    else if (i === parts.length - 1 && `${part}_other` in record) return true;
    else return false;
  }
  return typeof node === 'string';
}

const used = new Set<string>();
for (const text of Object.values(sources)) {
  for (const m of text.matchAll(/\bt\(\s*'([a-zA-Z][\w]*(?:\.[\w]+)+)'/g)) used.add(m[1] as string);
}

describe('text keys', () => {
  it('finds the keys in the code', () => {
    expect(used.size).toBeGreaterThan(100);
  });
  it.each([...used].sort())('%s exists in de and en', (key) => {
    expect(has(de, key), `de: ${key}`).toBe(true);
    expect(has(en, key), `en: ${key}`).toBe(true);
  });
});
