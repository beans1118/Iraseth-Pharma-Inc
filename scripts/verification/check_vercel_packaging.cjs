// Targeted offline packaging checks using Vite's existing glob dependency.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const glob = require('../../frontend/node_modules/picomatch');
const root = path.resolve(__dirname, '../..');
const read = (name) => JSON.parse(fs.readFileSync(path.join(root, name), 'utf8'));
const excluded = glob(read('vercel.json').functions['app.py'].excludeFiles, {dot: true});

for (const name of [
  '.env', '.env.production', 'backend/.env', 'backend/.env.production', 'storefront/.env',
  '.local-system/runtime.json', 'backend/.venv/Lib/private.py', 'backend/backups/data.json',
  'scripts/local/approval.key', 'signing.pem', 'approval.key', 'backup.bson.gz', 'private.db',
  '.venv/Lib/private.py', 'node_modules/private.js', 'backups/data.json',
  '.aws/credentials', '.git/config', '.vercel/project.json',
]) {
  assert(excluded(name), `Private/local path must be excluded: ${name}`);
}
for (const name of [
  'app.py', '.python-version', 'requirements.txt', 'backend/requirements.txt',
  'api/company/app.py', 'api/developer/wsgi.py', 'backend/modules/accounts/service.py',
  'resources/brochure/Core Product A5 (2).pdf', 'resources/brochure/import-manifest.json',
]) {
  assert(!excluded(name) && fs.existsSync(path.join(root, name)), `Required runtime file missing/excluded: ${name}`);
}
for (const application of ['frontend', 'storefront', 'developer-admin']) {
  const manifest = read(`${application}/package.json`);
  const locked = read(`${application}/package-lock.json`).packages[''];
  assert.equal(manifest.engines.node, '24.x');
  assert.deepEqual(manifest.engines, locked.engines);
  assert.deepEqual(manifest.dependencies, locked.dependencies);
  assert.deepEqual(manifest.devDependencies, locked.devDependencies);
  read(`${application}/vercel.json`);
}
console.log('Vercel packaging checks passed: private exclusions, runtime files, UI manifests/locks and JSON configs.');
