// Copyright (c) 2026 Jonathan Yantis. MIT.
// Offline size and behavior check. No enrollment, wire codec or persistent keys.
import assert from 'node:assert/strict';
import {createCipheriv, createDecipheriv, createHash, generateKeyPairSync,
        randomBytes, sign, verify} from 'node:crypto';

const mode = 'chacha20-poly1305';
const options = {authTagLength: 16};
const sender = randomBytes(32);
const endpoints = randomBytes(32);
const serving = Buffer.from('synthetic cell/plan/lease/epoch/lane/physical-slot');
const seq = Buffer.alloc(12); // unique per fresh fixture key
const retry = Buffer.alloc(12);
retry.writeUInt32BE(1, 8);

function seal(key, nonce, associated, payload) {
  const cipher = createCipheriv(mode, key, nonce, options);
  cipher.setAAD(associated);
  return Buffer.concat([cipher.update(payload), cipher.final(), cipher.getAuthTag()]);
}

function open(key, nonce, associated, sealed) {
  const decipher = createDecipheriv(mode, key, nonce, options);
  decipher.setAAD(associated);
  decipher.setAuthTag(sealed.subarray(-16));
  return Buffer.concat([decipher.update(sealed.subarray(0, -16)), decipher.final()]);
}

const reading = Buffer.alloc(16, 0x35);
const header = Buffer.alloc(8, 0x17);
const direct = seal(sender, seq, serving, Buffer.concat([header, reading]));
assert.equal(direct.length, 40);
assert.deepEqual(open(sender, seq, serving, direct), Buffer.concat([header, reading]));
const second = seal(sender, retry, serving, Buffer.concat([header, reading]));
assert.equal(second.length, direct.length);
assert.notDeepEqual(second, direct);
const damaged = Buffer.from(direct);
damaged[0] ^= 1;
assert.throws(() => open(sender, seq, serving, damaged));
assert.throws(() => open(sender, seq, Buffer.from('other context'), direct));

// Preserve one end-to-end envelope across hops. Only the outer wrapper changes.
const route = Buffer.alloc(8, 0x29);
const inner = Buffer.concat([route, seal(endpoints, seq, route, reading)]);
const visited = randomBytes(32);
const wrapped = seal(visited, seq, serving, Buffer.concat([header, inner]));
assert.equal(inner.length, 40);
assert.equal(wrapped.length, 64);
const forwarded = open(visited, seq, serving, wrapped).subarray(header.length);
assert.deepEqual(forwarded, inner);
assert.throws(() => open(visited, seq, route, forwarded.subarray(route.length)));
assert.deepEqual(open(endpoints, seq, route, forwarded.subarray(route.length)), reading);
console.log('PASS ChaCha20-Poly1305 fixture, 16 B reading, 40 B direct, 64 B nested');

// One status and message reference, bound to this exact end-to-end object.
const digest = bytes => createHash('sha256').update(bytes).digest();
const receiptKey = randomBytes(32);
const status = Buffer.alloc(8, 0x26);
const receipt = seal(receiptKey, seq, digest(inner), status);
assert.equal(receipt.length + 8 + 16, 48);
assert.deepEqual(open(receiptKey, seq, digest(inner), receipt), status);
assert.throws(() => open(receiptKey, seq, digest(direct), receipt));

// A subscriber has the group key. The tower also signs a commitment on its page.
const group = randomBytes(32);
const {privateKey, publicKey} = generateKeyPairSync('ed25519');
const samplePair = Buffer.concat([header, reading, reading]);
const update = seal(group, seq, serving, samplePair);
assert.equal(update.length, 56);
const pageBody = bytes => Buffer.concat([serving, digest(bytes)]);
const signature = sign(null, pageBody(update), privateKey);
assert.equal(signature.length, 64);
assert(verify(null, pageBody(update), publicKey, signature));
const different = seal(group, retry, serving, samplePair);
assert(!verify(null, pageBody(different), publicKey, signature));
console.log('PASS receipt binding, 48 B wrapped receipt, 56 B group update and page commitment');
