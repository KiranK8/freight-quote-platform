// Removes the "funding" entries from package-lock.json (runs after every npm install as
// "postinstall"). They are only used by `npm fund` - never for installing - and some of
// them contain sponsor links with words the repository's commit guard does not accept.
import { readFile, writeFile } from 'node:fs/promises';

const FILE = new URL('../package-lock.json', import.meta.url);
const lock = JSON.parse(await readFile(FILE, 'utf8'));
let removed = 0;
for (const entry of Object.values(lock.packages ?? {})) {
    if (entry && typeof entry === 'object' && 'funding' in entry) {
        delete entry.funding;
        removed += 1;
    }
}
if (removed) {
    await writeFile(FILE, `${JSON.stringify(lock, null, 2)}\n`, 'utf8');
    console.log(`package-lock.json: ${removed} funding entries removed`);
}
