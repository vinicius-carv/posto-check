export const RECORD_EMPTY = 'Sem registros da ANP desde 2019';
const TIP_NONE = 'Não encontramos associação entre preço baixo e ocorrências nos dados — ver metodologia.';

export function badge(gap, finding, uf) {
  if (gap == null) return null;
  const text = gap < 0
    ? `${Math.round(-gap * 100)}% abaixo da mediana do município`
    : `${Math.round(gap * 100)}% acima da mediana do município`;
  return { text, tip: findingNote(finding, uf) ?? TIP_NONE };
}

const names = (ufs) => (ufs.length === 1 ? ufs[0] : `${ufs.slice(0, -1).join(', ')} e ${ufs.at(-1)}`);

// Visible (touch-friendly) copy of the badge tip; null when the finding is not shown.
// A finding scoped to some UFs (finding.ufs) is shown only there; elsewhere a neutral line.
export function findingNote(finding, uf) {
  if (!finding?.shown) return null;
  if (!finding.ufs || finding.ufs.includes(uf)) return finding.sentence;
  return `A análise de preço baixo se baseou em postos de ${names(finding.ufs)}; para este estado não há dados suficientes — ver metodologia.`;
}

export function highlight({ count, last }) {
  if (!count) return 'Sem ocorrências de combustível fora do padrão ou bomba irregular desde 2019';
  const [y, m] = last.split('-');
  const what = count === 1 ? '1 ocorrência' : `${count} ocorrências`;
  return `${what} de combustível fora do padrão ou bomba irregular; última em ${m}/${y}`;
}

export const brl = (n) => `R$ ${n.toFixed(2).replace('.', ',')}`;
export const brDate = (iso) => iso.split('-').reverse().join('/');

// Plain-text description of one record item, as ANP recorded it.
export function recordLine(r) {
  if (r.type === 'fiscalizacao')
    return { title: r.procedure || 'Fiscalização', detail: (r.results || []).join('; ') };
  return {
    title: 'Análise de qualidade (PMQC)',
    detail: `${r.product}: ${r.ok ? 'dentro do padrão' : `fora do padrão em ${(r.failed || []).join(', ')}`}`,
  };
}

// ANP lists the distributor; drivers know the pump brand.
const BRANDS = { VIBRA: 'Petrobras (Vibra)', RAIZEN: 'Shell (Raízen)', 'RAIZEN MIME': 'Shell (Raízen)', BRANCA: 'Sem bandeira' };
export const brandLabel = (b) => BRANDS[b] ?? b;
export const isBranded = (b) => Boolean(b) && b !== 'BRANCA';
