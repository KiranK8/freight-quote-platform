// Generates src/api/schema.ts (TypeScript types of every API request and answer) from the
// quote API's OpenAPI description, so the website and the API cannot drift apart.
//
//   npm run gen:api     write src/api/schema.ts
//   npm run check:api   fail (exit 1) when src/api/schema.ts differs from the API code
//
// The description comes from the API's code (python -m quote_api.openapi, phase 11: the
// API has no port on the host any more), so no running API is needed.
import { execFileSync } from 'node:child_process';
import { readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import openapiTS, { astToString } from 'openapi-typescript';

const ROOT = path.resolve(import.meta.dirname, '../..');
const PYTHON = path.join(
    ROOT,
    '.venv',
    process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python',
);
const TARGET = new URL('../src/api/schema.ts', import.meta.url);
const HEADER =
    '// Types of the quote API, generated from its OpenAPI description by `npm run gen:api`.\n' +
    '// Do not edit by hand; run the script again after an API change.\n\n';

async function generate() {
    const out = execFileSync(PYTHON, ['-m', 'quote_api.openapi'], {
        cwd: ROOT,
        encoding: 'utf8',
        maxBuffer: 64 * 1024 * 1024,
    });
    const spec = JSON.parse(out);
    // A field with a default may be left out by the sender: optional in TypeScript.
    // (Answers mark every field as required in their schema, contract 1.2.)
    const ast = await openapiTS(spec, { defaultNonNullable: false });
    return HEADER + astToString(ast);
}

const check = process.argv.includes('--check');
try {
    const text = await generate();
    if (check) {
        const current = await readFile(TARGET, 'utf8').catch(() => '');
        if (current !== text) {
            console.error('src/api/schema.ts differs from the API code: run "npm run gen:api".');
            process.exit(1);
        }
        console.log('API types are up to date.');
    } else {
        await writeFile(TARGET, text, 'utf8');
        console.log('written src/api/schema.ts');
    }
} catch (error) {
    console.error(`Cannot read the API description: ${error.message}`);
    console.error('Start the API first (docs/runbook.md, "Quote API").');
    process.exit(2);
}
