// Unit tests for the Content-Security-Policy text.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildCsp } from '../app/lib/csp.ts';

const directives = (csp: string) =>
  new Map(csp.split('; ').map((d) => [d.split(' ')[0], d.split(' ').slice(1)] as const));

test('production policy runs only scripts with the nonce', () => {
  const csp = directives(buildCsp({ nonce: 'abc', apiUrl: 'https://example.com/api/v1', mediaHost: 'example.com' }));
  assert.deepEqual(csp.get('script-src'), ["'self'", "'nonce-abc'", "'strict-dynamic'"]);
  assert.deepEqual(csp.get('connect-src'), ["'self'", 'https://example.com']);
  assert.deepEqual(csp.get('frame-ancestors'), ["'none'"]);
});

test('missing hosts leave nothing behind', () => {
  const csp = buildCsp({ nonce: 'abc', apiUrl: 'http://localhost:8000/api/v1' });
  assert.ok(!csp.includes('undefined') && !csp.includes('https://;') && !csp.includes('  '));
});

test('media may come from the bucket, scripts may not', () => {
  const csp = directives(buildCsp({ nonce: 'abc', apiUrl: 'https://example.com/api/v1', s3Host: 'b.s3.amazonaws.com' }));
  assert.ok(csp.get('img-src')?.includes('https://b.s3.amazonaws.com'));
  assert.ok(csp.get('media-src')?.includes('https://b.s3.amazonaws.com'));
  assert.ok(!csp.get('script-src')?.includes('https://b.s3.amazonaws.com'));
});
