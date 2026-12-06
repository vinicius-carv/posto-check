import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { badge, findingNote, highlight, RECORD_EMPTY, brandLabel, isBranded } from './card.js';

test('badge null gap', () => assert.equal(badge(null, null), null));
test('badge below', () => assert.equal(badge(-0.123, null).text, '12% abaixo da mediana do município'));
test('badge above', () => assert.equal(badge(0.071, null).text, '7% acima da mediana do município'));
test('badge tip with finding', () => assert.equal(badge(-0.2, { shown: true, sentence: 'X' }).tip, 'X'));
test('badge tip without finding', () =>
  assert.equal(badge(-0.2, null).tip, 'Não encontramos associação entre preço baixo e ocorrências nos dados — ver metodologia.'));

test('findingNote', () => {
  assert.equal(findingNote({ shown: true, sentence: 'X' }), 'X');
  assert.equal(findingNote({ shown: false, sentence: 'X' }), null);
  assert.equal(findingNote(undefined), null);
});

test('finding scoped to UFs', () => {
  const f = { shown: true, sentence: 'X', ufs: ['SP'] };
  assert.equal(findingNote(f, 'SP'), 'X');
  assert.equal(badge(-0.2, f, 'SP').tip, 'X');
  const other = 'A análise de preço baixo se baseou em postos de SP; para este estado não há dados suficientes — ver metodologia.';
  assert.equal(findingNote(f, 'RJ'), other);
  assert.equal(badge(-0.2, f, 'RJ').tip, other);
  assert.match(findingNote({ ...f, ufs: ['RJ', 'SP'] }, 'MG'), /postos de RJ e SP;/);
  assert.equal(findingNote({ shown: true, sentence: 'X' }, 'MG'), 'X');
  assert.doesNotMatch(other, /suspeit|fraude|arriscad|risco/i);
});

const base = 'ocorrência de combustível fora do padrão ou bomba irregular';
test('highlight 0', () =>
  assert.equal(highlight({ count: 0, last: null }), 'Sem ocorrências de combustível fora do padrão ou bomba irregular desde 2019'));
test('highlight 1', () => assert.equal(highlight({ count: 1, last: '2025-03-14' }), `1 ${base}; última em 03/2025`));
test('highlight 3', () => assert.equal(highlight({ count: 3, last: '2025-03-14' }), `3 ocorrências de combustível fora do padrão ou bomba irregular; última em 03/2025`));
test('RECORD_EMPTY', () => assert.equal(RECORD_EMPTY, 'Sem registros da ANP desde 2019'));

test('copy guard', () => {
  for (const f of ['card.js', 'app.js', 'index.html', 'como-calculamos.html'])
    assert.doesNotMatch(readFileSync(new URL(f, import.meta.url), 'utf8'), /suspeit|fraude|arriscad|risco/i, f);
});

test('brandLabel maps distributors to pump brands', () => {
  assert.equal(brandLabel('VIBRA'), 'Petrobras (Vibra)');
  assert.equal(brandLabel('RAIZEN'), 'Shell (Raízen)');
  assert.equal(brandLabel('RAIZEN MIME'), 'Shell (Raízen)');
  assert.equal(brandLabel('BRANCA'), 'Sem bandeira');
  assert.equal(brandLabel('IPIRANGA'), 'IPIRANGA');
});

test('isBranded', () => {
  assert.equal(isBranded('BRANCA'), false);
  assert.equal(isBranded(''), false);
  assert.equal(isBranded('IPIRANGA'), true);
  assert.equal(isBranded('SABBÁ'), true);
});
