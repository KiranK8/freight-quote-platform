// Bundle size report after `npm run build`: every JavaScript and CSS file in dist/assets,
// raw and gzip-compressed (what the browser downloads), and the budget check: the
// JavaScript the first page loads (the files dist/index.html references; everything else
// is loaded lazily when a page is opened) must stay below 300 KB gzip. CSS is reported
// separately.
import { readdir, readFile } from 'node:fs/promises';
import { gzipSync } from 'node:zlib';

const DIST = new URL('../dist/', import.meta.url);
const BUDGET_KB = 300;

const html = await readFile(new URL('index.html', DIST), 'utf8');
const initial = new Set([...html.matchAll(/assets\/([^"']+)/g)].map((m) => m[1]));
const files = (await readdir(new URL('assets/', DIST))).filter((f) => /\.(js|css)$/.test(f));
let js = 0;
let css = 0;
for (const name of files.sort()) {
    const data = await readFile(new URL(`assets/${name}`, DIST));
    const gz = gzipSync(data).length;
    const first = initial.has(name);
    if (first && name.endsWith('.js')) js += gz;
    if (first && name.endsWith('.css')) css += gz;
    const kb = (data.length / 1024).toFixed(1).padStart(8);
    const gzKb = (gz / 1024).toFixed(1).padStart(7);
    console.log(`${name.padEnd(44)} ${kb} KB ${gzKb} KB gzip  ${first ? 'first page' : 'lazy'}`);
}
console.log(
    `
First page: JavaScript ${(js / 1024).toFixed(1)} KB gzip (budget ${BUDGET_KB} KB), CSS ${(css / 1024).toFixed(1)} KB gzip`,
);
if (js / 1024 > BUDGET_KB) {
    console.error('Bundle budget exceeded.');
    process.exit(1);
}
