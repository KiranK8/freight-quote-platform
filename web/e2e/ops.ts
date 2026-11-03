// Helpers of the phase 12 end-to-end tests: e-mails in Mailpit (its HTTP API), Airflow
// DAG runs and database queries inside the containers. The stack runs in test mode
// (freight_test): API, mailer and Airflow all point at it.
import { expect } from '@playwright/test';
import { execFileSync } from 'node:child_process';
import { readFileSync } from 'node:fs';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '../..');

function env(key: string, fallback = ''): string {
  const text = readFileSync(path.join(ROOT, '.env'), 'utf8');
  const line = text.split(/\r?\n/).find((l) => l.startsWith(`${key}=`));
  return line ? line.slice(key.length + 1).trim() : fallback;
}

const MAILPIT = `http://127.0.0.1:${env('MAILPIT_UI_PORT', '8025')}`;
const STACK = env('STACK_NAME', 'freight');

export interface MailSummary {
  ID: string;
  Subject: string;
  To: { Address: string }[];
  Attachments: number;
}

/** Wait (the mailer sends every 30 s) for an e-mail to `to` whose subject contains `subject`. */
export async function waitForMail(to: string, subject: string, timeoutMs = 120_000) {
  let found: MailSummary | undefined;
  await expect
    .poll(
      async () => {
        const query = encodeURIComponent(`to:"${to}" subject:"${subject}"`);
        const answer = await fetch(`${MAILPIT}/api/v1/search?query=${query}&limit=5`);
        const data = (await answer.json()) as { messages: MailSummary[] };
        found = data.messages[0];
        return found?.Subject ?? '';
      },
      { timeout: timeoutMs, intervals: [3_000] },
    )
    .toContain(subject);
  return found as MailSummary;
}

/** Names of the attachments of one e-mail. */
export async function attachments(id: string): Promise<string[]> {
  const answer = await fetch(`${MAILPIT}/api/v1/message/${id}`);
  const data = (await answer.json()) as { Attachments: { FileName: string }[] };
  return data.Attachments.map((a) => a.FileName);
}

/** The text part of one e-mail. */
export async function mailText(id: string): Promise<string> {
  const answer = await fetch(`${MAILPIT}/api/v1/message/${id}`);
  return ((await answer.json()) as { Text: string }).Text;
}

/** Run one DAG once, synchronously, on the test database ("airflow dags test"). */
export function runDag(dagId: string, extraEnv: Record<string, string> = {}) {
  const envArgs = Object.entries({ POSTGRES_DB: 'freight_test', ...extraEnv }).flatMap(([k, v]) => [
    '-e',
    `${k}=${v}`,
  ]);
  const out = execFileSync(
    'docker',
    // Airflow writes its log to stderr: merged, so the run's result line can be checked
    [
      'exec',
      ...envArgs,
      `${STACK}-airflow-scheduler`,
      'bash',
      '-c',
      `airflow dags test ${dagId} 2>&1`,
    ],
    { encoding: 'utf8', timeout: 15 * 60_000, maxBuffer: 64 * 1024 * 1024 },
  );
  expect(out).toMatch(/DagRun Finished: dag_id=\S+.*state=success/);
}

/** One value from the test database (psql in the database container, admin user). */
export function sql(query: string): string {
  return execFileSync(
    'docker',
    [
      'exec',
      `${STACK}-db`,
      'psql',
      '-U',
      env('POSTGRES_USER'),
      '-d',
      'freight_test',
      '-tAc',
      query,
    ],
    { encoding: 'utf8' },
  ).trim();
}
