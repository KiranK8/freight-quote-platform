// Runs Playwright with its browser inside the project (node_modules, ignored by Git)
// instead of the user profile: PLAYWRIGHT_BROWSERS_PATH=0.
//   npm run e2e:install   download Chromium once (about 150 MB)
//   npm run e2e           run the end-to-end tests against the Docker stack
import { spawnSync } from 'node:child_process';

const args = process.argv.slice(2);
const result = spawnSync('npx', ['playwright', ...args], {
    stdio: 'inherit',
    shell: true,
    env: { ...process.env, PLAYWRIGHT_BROWSERS_PATH: '0' },
});
process.exit(result.status ?? 1);
