// Unit tests for the memorial form date rules (mirror backend MemorialPageContentMixin.validate).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {
  EMPTY_FORM,
  getDateErrors,
  getLifeErrors,
  todayLocal,
  type FormState,
} from '../components/memorial-form/formTypes.ts';

const civil = (patch: Partial<FormState> = {}): FormState => ({
  ...EMPTY_FORM, first_name: 'John', last_name: 'Doe',
  birth_date: '1940-03-01', death_date: '2020-05-02', ...patch,
});
const military = (patch: Partial<FormState> = {}): FormState => civil({
  page_type: 'military', service_start: '1960-01-01', service_end: '1964-01-01', ...patch,
});

test('valid civilian and military forms have no date errors', () => {
  assert.deepEqual(getDateErrors(civil()), {});
  assert.deepEqual(getDateErrors(military()), {});
});

test('future dates and years before 1800 are rejected', () => {
  assert.ok(getDateErrors(civil({ death_date: '2999-01-01' })).death_date);
  assert.ok(getDateErrors(civil({ birth_date: '1799-12-31' })).birth_date);
  assert.ok(getDateErrors(civil({ birth_date: '', death_date: todayLocal() })).death_date === undefined);
});

test('passing before birth is rejected', () => {
  assert.ok(getDateErrors(civil({ death_date: '1930-01-01' })).death_date);
});

test('service must lie within the lifetime', () => {
  assert.ok(getDateErrors(military({ service_start: '1930-01-01' })).service_start);
  assert.ok(getDateErrors(military({ service_end: '2021-01-01' })).service_end);
  assert.deepEqual(getDateErrors(military({ death_date: '1964-01-01' })), {});
});

test('service dates are ignored on a civilian memorial', () => {
  assert.deepEqual(getDateErrors(civil({ service_start: '1800-01-01' })), {});
});

test('award before birth is rejected, posthumous award is fine', () => {
  const before = military({ awards: [{ key: 'a', name: 'Medal', date: '1930-01-01', description: '' }] });
  assert.ok(getLifeErrors(before).a);
  const after = military({ awards: [{ key: 'a', name: 'Medal', date: '2021-01-01', description: '' }] });
  assert.deepEqual(getLifeErrors(after), {});
});

test('todayLocal is the local calendar day', () => {
  const d = new Date();
  assert.equal(todayLocal(), `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`);
});
