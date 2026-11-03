// Runs Playwright with its browser inside the project (node_modules, ignored by Git)
// instead of the user profile: PLAYWRIGHT_BROWSERS_PATH=0.
//   npm run e2e:install   download Chromium once (about 150 MB)
//   npm run e2e           run the end-to-end tests against the Docker stack
import { execSync, spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';

// Node (test helpers that call the stack directly) trusts Caddy's local root certificate
const ca = path.resolve(import.meta.dirname, '../../certs/caddy-root.crt');

const args = process.argv.slice(2);

// The tests commit requests: never against the development database (decision 102).
// Airflow must not start its scheduled runs meanwhile: they would overlap with the runs
// the tests start themselves.
function containerEnv(service, name, fallback) {
    try {
        return execSync(`docker compose exec -T ${service} printenv ${name}`, {
            cwd: path.resolve(import.meta.dirname, '../..'),
            encoding: 'utf8',
            stdio: ['ignore', 'pipe', 'ignore'],
        }).trim();
    } catch {
        return fallback;
    }
}
if (args[0] === 'test') {
    const database = containerEnv('api', 'POSTGRES_DB', '(api container not running)');
    const schedule = containerEnv(
        'airflow-scheduler',
        'AIRFLOW__SCHEDULER__USE_JOB_SCHEDULE',
        'false',
    );
    if (database !== 'freight_test' || schedule !== 'false') {
        console.error(
            `The API container uses "${database}" (needs freight_test) and the Airflow schedule ` +
                `is "${schedule}" (needs false). Start the stack in test mode ` +
                '(docs/runbook.md, "Tests against the containers") and run again.',
        );
        process.exit(1);
    }
}
const result = spawnSync('npx', ['playwright', ...args], {
    stdio: 'inherit',
    shell: true,
    env: {
        ...process.env,
        PLAYWRIGHT_BROWSERS_PATH: '0',
        ...(existsSync(ca) ? { NODE_EXTRA_CA_CERTS: ca } : {}),
    },
});
process.exit(result.status ?? 1);
