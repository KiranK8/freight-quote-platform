// `npm run dev`: the Vite development server with Caddy's root certificate trusted by
// Node (NODE_EXTRA_CA_CERTS), so the /api proxy can check https://localhost:8443.
// Export the certificate first: powershell -File ..\scripts\export_caddy_root.ps1
import { existsSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import path from 'node:path';

const ca = path.resolve(import.meta.dirname, '../../certs/caddy-root.crt');
if (!existsSync(ca)) {
    console.error(`${ca} is missing - run: powershell -File ../scripts/export_caddy_root.ps1`);
    process.exit(1);
}
const result = spawnSync('npx', ['vite', ...process.argv.slice(2)], {
    stdio: 'inherit',
    shell: true,
    env: { ...process.env, NODE_EXTRA_CA_CERTS: ca },
});
process.exit(result.status ?? 1);
