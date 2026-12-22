// Unit tests for the pure consent model. Run: npm test (Node >= 22.18 strips the TypeScript types).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  CATEGORIES,
  CONSENT_MAX_AGE_DAYS,
  POLICY_VERSION,
  acceptAll,
  deniedCategories,
  fromChoices,
  noneGranted,
  parseConsent,
  rejectAll,
  revokedCategories,
  serializeConsent,
} from '../components/consent/consentModel.ts';

const ID = '3f1c2a7e-9b4d-4c1e-8a2f-0d5e6b7c8a91';
const NOW = new Date('2026-12-22T10:00:00Z');

test('no stored value means no consent (banner shows)', () => {
  assert.equal(parseConsent(null, NOW), null);
  assert.equal(parseConsent('', NOW), null);
  assert.equal(parseConsent(undefined, NOW), null);
});

test('accept all grants every category', () => {
  const s = acceptAll(ID, NOW);
  assert.equal(s.action, 'accept_all');
  for (const c of CATEGORIES) assert.equal(s.categories[c], true);
  assert.equal(s.version, POLICY_VERSION);
  assert.equal(s.timestamp, NOW.toISOString());
});

test('reject keeps only necessary', () => {
  const s = rejectAll(ID, NOW);
  assert.deepEqual(s.categories, { necessary: true, functional: false, analytics: false, marketing: false });
  assert.deepEqual(deniedCategories(s), ['functional', 'analytics', 'marketing']);
});

test('nothing is pre-granted before a choice', () => {
  assert.deepEqual(noneGranted(), { necessary: true, functional: false, analytics: false, marketing: false });
  assert.deepEqual(deniedCategories(null), ['functional', 'analytics', 'marketing']);
});

test('custom choice: only explicit true is granted; necessary cannot be switched off', () => {
  // @ts-expect-error necessary is not an optional category; a tampered input must still be ignored
  const s = fromChoices({ functional: true, analytics: false, necessary: false }, ID, NOW);
  assert.equal(s.action, 'custom');
  assert.deepEqual(s.categories, { necessary: true, functional: true, analytics: false, marketing: false });
});

test('serialize → parse round-trips', () => {
  const s = fromChoices({ marketing: true }, ID, NOW);
  assert.deepEqual(parseConsent(serializeConsent(s), NOW), s);
});

test('a different policy version requires a new choice', () => {
  const stale = { ...acceptAll(ID, NOW), version: '2025-01-01' };
  assert.equal(parseConsent(JSON.stringify(stale), NOW), null);
});

test('a choice older than the maximum age requires a new choice', () => {
  const old = acceptAll(ID, new Date(NOW.getTime() - (CONSENT_MAX_AGE_DAYS + 1) * 86_400_000));
  assert.equal(parseConsent(serializeConsent(old), NOW), null);
  const recent = acceptAll(ID, new Date(NOW.getTime() - (CONSENT_MAX_AGE_DAYS - 1) * 86_400_000));
  assert.notEqual(parseConsent(serializeConsent(recent), NOW), null);
});

test('malformed or tampered values are rejected or sanitised', () => {
  assert.equal(parseConsent('{not json', NOW), null);
  assert.equal(parseConsent('"text"', NOW), null);
  assert.equal(parseConsent(JSON.stringify({ ...acceptAll(ID, NOW), id: '' }), NOW), null);
  assert.equal(parseConsent(JSON.stringify({ ...acceptAll(ID, NOW), timestamp: 'yesterday' }), NOW), null);
  assert.equal(parseConsent(JSON.stringify({ ...acceptAll(ID, NOW), categories: null }), NOW), null);
  const tampered = { ...rejectAll(ID, NOW), categories: { necessary: false, analytics: 'yes', extra: true } };
  const parsed = parseConsent(JSON.stringify(tampered), NOW);
  assert.deepEqual(parsed?.categories, { necessary: true, functional: false, analytics: false, marketing: false });
});

test('revoked categories: granted before, refused now', () => {
  const all = acceptAll(ID, NOW);
  const some = fromChoices({ functional: true }, ID, NOW);
  assert.deepEqual(revokedCategories(all, some), ['analytics', 'marketing']);
  assert.deepEqual(revokedCategories(some, all), []);
  assert.deepEqual(revokedCategories(null, rejectAll(ID, NOW)), []);
  assert.deepEqual(revokedCategories(all, rejectAll(ID, NOW)), ['functional', 'analytics', 'marketing']);
});
