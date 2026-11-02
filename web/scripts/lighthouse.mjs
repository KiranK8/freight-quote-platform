// Lighthouse (npm CLI, run with the Chromium of the E2E tests) on the start page, the
// request form and a quote page, against the running stack in test mode:
//   npm run lighthouse                 Lighthouse's default: a phone on slow 4G
//   npm run lighthouse -- --desktop    desktop profile
// The quote page is a guest's private link: a guest request of the acceptance set is sent
// first (test database only - the script refuses otherwise, like the E2E runner).
// Reports: web/test-results/lighthouse/<page>.report.html (ignored by Git).
import { execSync, spawnSync } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync, readdirSync } from 'node:fs';
import https from 'node:https';
import path from 'node:path';

const ROOT = path.resolve(import.meta.dirname, '../..');
const BASE = process.env.WEB_URL ?? 'https://localhost:8443';
const OUT = path.resolve(import.meta.dirname, '../test-results/lighthouse');
const MIN = 90; // performance, accessibility and best practices
const DESKTOP = process.argv.includes('--desktop');

const database = execSync('docker compose exec -T api printenv POSTGRES_DB', {
    cwd: ROOT,
    encoding: 'utf8',
}).trim();
if (database !== 'freight_test') {
    console.error(`The API container uses "${database}", not freight_test (docs/runbook.md).`);
    process.exit(1);
}

const browsers = path.resolve(
    import.meta.dirname,
    '../node_modules/playwright-core/.local-browsers',
);
const chromium = readdirSync(browsers).find((d) => /^chromium-\d+$/.test(d));
const chrome = chromium && path.join(browsers, chromium, 'chrome-win64', 'chrome.exe');
if (!chrome || !existsSync(chrome)) {
    console.error('Chromium not found: run "npm run e2e:install" first.');
    process.exit(1);
}

// a guest request (REQ-0003 of the acceptance set) for the quote page
const body = JSON.parse(
    readFileSync(path.join(ROOT, 'tests/acceptance/requests/REQ-0003.json'), 'utf8'),
);
body.request_id = crypto.randomUUID();
// verified against Caddy's exported local root certificate (certs/caddy-root.crt)
const answer = await new Promise((resolve, reject) => {
    const request = https.request(
        `${BASE}/api/v1/quotes`,
        {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            ca: readFileSync(path.join(ROOT, 'certs/caddy-root.crt')),
        },
        (response) => {
            let text = '';
            response.on('data', (chunk) => (text += chunk));
            response.on('end', () => resolve({ status: response.statusCode, text }));
        },
    );
    request.on('error', reject);
    request.end(JSON.stringify(body));
});
const quote = JSON.parse(answer.text);
if (!quote.guest_link) {
    console.error('No guest link in the answer', answer.status, quote);
    process.exit(1);
}

const pages = [
    ['home', '/'],
    ['request', '/request'],
    ['quote', quote.guest_link],
];
mkdirSync(OUT, { recursive: true });
let failed = false;
for (const [name, route] of pages) {
    const file = path.join(OUT, DESKTOP ? `${name}-desktop` : name);
    const run = spawnSync(
        'npx',
        [
            'lighthouse',
            `${BASE}${route}`,
            '--quiet',
            ...(DESKTOP ? ['--preset=desktop'] : []),
            '--only-categories=performance,accessibility,best-practices',
            '--output=json',
            '--output=html',
            `--output-path=${file}`,
            `--chrome-path="${chrome}"`,
            '--chrome-flags="--headless=new --ignore-certificate-errors"',
        ],
        { shell: true, stdio: ['ignore', 'ignore', 'inherit'] },
    );
    if (run.status !== 0) {
        console.error(`lighthouse failed for ${name}`);
        failed = true;
        continue;
    }
    const report = JSON.parse(readFileSync(`${file}.report.json`, 'utf8'));
    const scores = Object.fromEntries(
        Object.values(report.categories).map((c) => [c.id, Math.round(c.score * 100)]),
    );
    const low = Object.entries(scores).filter(([, v]) => v < MIN);
    if (low.length) failed = true;
    console.log(
        `${name.padEnd(8)} performance ${scores.performance}  accessibility ${scores.accessibility}  ` +
            `best practices ${scores['best-practices']}${low.length ? '  <-- below ' + MIN : ''}`,
    );
}
process.exit(failed ? 1 : 0);
