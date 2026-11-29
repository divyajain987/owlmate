#!/usr/bin/env node
/**
 * Generates one ES256 keypair per calling service and writes an env file per
 * service into .secrets/ (git-ignored):
 *
 *   .secrets/gateway.env   SERVICE_NAME, SERVICE_PRIVATE_KEY_B64
 *   .secrets/qbank.env     SERVICE_NAME, SERVICE_PRIVATE_KEY_B64
 *   .secrets/data.env      SERVICE_NAME, TRUSTED_SERVICE_KEYS (gateway, qbank)
 *   .secrets/ai.env        SERVICE_NAME, TRUSTED_SERVICE_KEYS (gateway)
 *
 * Copy each file's values into that service's secrets on your host (Railway,
 * Kubernetes, etc). A private key never leaves the service it belongs to; callees
 * only ever receive public keys.
 *
 * Usage: node scripts/gen-service-keys.mjs [--force]
 */
import { generateKeyPairSync } from 'node:crypto';
import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

// Who may call whom. Keep in sync with each callee's own policy (e.g. owlmate-data/src/auth.ts).
const TRUST = {
  data: ['gateway', 'qbank'],
  ai: ['gateway'],
};

const callers = [...new Set(Object.values(TRUST).flat())];
const outDir = join(new URL('..', import.meta.url).pathname, '.secrets');

if (existsSync(outDir) && !process.argv.includes('--force')) {
  console.error('.secrets/ already exists. Re-run with --force to replace every key.');
  process.exit(1);
}
mkdirSync(outDir, { recursive: true, mode: 0o700 });

const b64 = (pem) => Buffer.from(pem).toString('base64');
const publicKeys = {};

for (const name of callers) {
  const { privateKey, publicKey } = generateKeyPairSync('ec', { namedCurve: 'P-256' });
  publicKeys[name] = b64(publicKey.export({ type: 'spki', format: 'pem' }));
  const priv = b64(privateKey.export({ type: 'pkcs8', format: 'pem' }));
  writeFileSync(join(outDir, `${name}.env`), `SERVICE_NAME=${name}\nSERVICE_PRIVATE_KEY_B64=${priv}\n`, { mode: 0o600 });
}

for (const [callee, allowed] of Object.entries(TRUST)) {
  const trusted = Object.fromEntries(allowed.map((c) => [c, publicKeys[c]]));
  writeFileSync(
    join(outDir, `${callee}.env`),
    `SERVICE_NAME=${callee}\nTRUSTED_SERVICE_KEYS='${JSON.stringify(trusted)}'\n`,
    { mode: 0o600 },
  );
}

console.log(`Wrote ${callers.length + Object.keys(TRUST).length} env files to .secrets/`);
for (const [callee, allowed] of Object.entries(TRUST)) console.log(`  ${callee} trusts: ${allowed.join(', ')}`);
