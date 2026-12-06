import { test } from 'node:test';
import assert from 'node:assert/strict';
import { search } from './search.js';

const idx = [
  { id: 'sp-sao-paulo', uf: 'SP', municipio: 'SÃO PAULO', n_stations: 900 },
  { id: 'rs-bom-jesus', uf: 'RS', municipio: 'BOM JESUS', n_stations: 3 },
  { id: 'pb-bom-jesus', uf: 'PB', municipio: 'BOM JESUS', n_stations: 5 },
];

test('accent/case-insensitive', () => assert.equal(search('sao paulo', idx)[0].id, 'sp-sao-paulo'));
test('AND of words incl. uf', () => assert.deepEqual(search('bom jesus rs', idx).map((e) => e.id), ['rs-bom-jesus']));
test('ranked by n_stations desc', () => assert.deepEqual(search('bom jesus', idx).map((e) => e.id), ['pb-bom-jesus', 'rs-bom-jesus']));
test('no match', () => assert.deepEqual(search('xyz', idx), []));
test('max 20', () => {
  const many = Array.from({ length: 30 }, (_, i) => ({ id: `${i}`, uf: 'SP', municipio: 'X', n_stations: i }));
  assert.equal(search('x', many).length, 20);
});
