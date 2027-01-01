// Copyright (c) 2026 Jonathan Yantis. MIT. Review only. No private key output.
import {generateKeyPairSync, sign, verify} from 'node:crypto';
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const {privateKey,publicKey} = generateKeyPairSync('ed25519');
const inputs = JSON.parse(readFileSync(0,'utf8'));
const signatures = inputs.map(encoded => {
  const body = Buffer.from(encoded,'base64');
  const sig = sign(null,body,privateKey);
  assert.equal(sig.length,64);
  assert(verify(null,body,publicKey,sig));
  const changed = Buffer.from(body);
  changed[changed.length-1] ^= 1;
  assert(!verify(null,changed,publicKey,sig));
  assert(!verify(null,body.subarray(0,body.length-1),publicKey,sig));
  return sig.toString('base64');
});
const publicPem = publicKey.export({type:'spki',format:'pem'});
process.stdout.write(JSON.stringify({publicPem,signatures}));
