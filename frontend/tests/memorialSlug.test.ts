import assert from 'node:assert/strict';
import { test } from 'node:test';
import { isMemorialSlug } from '../app/lib/memorialSlug.ts';

test('generated slugs are accepted', () => {
  for (const slug of ['ab12-cd34-ef56', 'sh2-98x-z1', 'abcd-efgh-ijkl']) assert.equal(isMemorialSlug(slug), true);
});

test('ordinary unknown addresses are not memorials', () => {
  for (const path of ['about', 'wp-login.php', 'Pricing', '.env', 'a%20b', '-', '']) assert.equal(isMemorialSlug(path), false);
});
