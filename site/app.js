import { search } from './search.js';
import { badge, findingNote, highlight, brDate, recordLine, RECORD_EMPTY, brandLabel, isBranded } from './card.js';

const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) e[k] = v;
  e.append(...kids.filter((k) => k != null));
  return e;
};
const getJson = (u) => fetch(u).then((r) => { if (!r.ok) throw new Error(u); return r.json(); });

let idx = [], meta = {}, muni = null, sel = -1, matches = [];

function renderResults() {
  const ul = $('results');
  ul.replaceChildren(...matches.map((m, i) => {
    const b = el('button', { type: 'button', className: 'muni', textContent: `${m.municipio} — ${m.uf} (${m.n_stations} postos)` });
    b.setAttribute('aria-selected', String(i === sel));
    b.onclick = () => choose(m);
    return el('li', {}, b);
  }));
  $('status').textContent = $('q').value.trim() && !matches.length ? 'Nenhum município encontrado.' : '';
}

async function choose(m) {
  matches = []; renderResults();
  $('q').value = `${m.municipio} — ${m.uf}`;
  $('status').textContent = 'Carregando…';
  try {
    muni = await getJson(`data/m/${m.id}.json`);
    $('status').textContent = '';
    $('filters').hidden = false;
    $('summary').hidden = false;
    renderStations();
  } catch {
    $('status').textContent = 'Não foi possível carregar os dados deste município.';
  }
}

function recordItem(r) {
  const { title, detail } = recordLine(r);
  const li = el('li', { className: r.event ? 'event' : '' },
    el('strong', {}, `${brDate(r.date)} · ${title}`), r.event ? el('span', { className: 'tag' }, ' ocorrência') : null,
    el('div', {}, detail));
  return li;
}

function card(s, product) {
  const p = s.prices[product];
  const b = badge(p.gap, meta.finding, muni.uf);
  return el('li', { className: 'card' },
    el('div', { className: 'info' },
      el('h3', {}, s.name),
      el('p', { className: 'addr' }, s.address),
      el('span', { className: 'flag' }, brandLabel(s.bandeira)),
      b ? el('span', { className: 'badge', title: b.tip, textContent: b.text }) : null,
      el('p', { className: s.events.count ? 'highlight has-events' : 'highlight' }, highlight(s.events))),
    el('p', { className: 'totem' },
      el('span', { className: 'amount' }, el('span', {}, 'R$'), p.price.toFixed(2).replace('.', ',')),
      el('small', {}, `pesquisa de ${brDate(p.date)}`)),
    el('details', {},
      el('summary', {}, 'Histórico ANP'),
      s.record.length ? el('ul', { className: 'record' }, ...s.record.map(recordItem)) : el('p', {}, RECORD_EMPTY)));
}

function renderStations() {
  if (!muni) return;
  const product = $('product').value;
  const branded = $('branded').checked;
  const list = muni.stations.filter((s) => s.prices[product] && (!branded || isBranded(s.bandeira))).sort((a, b) => a.prices[product].price - b.prices[product].price);
  $('stations').replaceChildren(...list.map((s) => card(s, product)));
  const note = findingNote(meta.finding, muni.uf);
  $('finding').hidden = !note;
  if (note) $('finding').replaceChildren(el('a', { href: 'como-calculamos.html', textContent: note }));
  $('count').textContent = list.length ? `${list.length} postos${branded ? ' com bandeira' : ''} em ${muni.municipio} — ${muni.uf}, do mais barato ao mais caro.` : `Nenhum posto${branded ? ' com bandeira' : ''} com preço deste combustível.`;
}

$('q').addEventListener('input', () => { sel = -1; matches = search($('q').value, idx); renderResults(); });
$('q').addEventListener('keydown', (e) => {
  if (!matches.length) return;
  if (e.key === 'ArrowDown') { sel = Math.min(sel + 1, matches.length - 1); }
  else if (e.key === 'ArrowUp') { sel = Math.max(sel - 1, 0); }
  else if (e.key === 'Enter') { choose(matches[Math.max(sel, 0)]); return; }
  else return;
  e.preventDefault(); renderResults();
});
$('product').addEventListener('change', renderStations);
$('branded').addEventListener('change', renderStations);

const fmt = (iso) => (iso ? brDate(iso) : '—');
Promise.all([getJson('data/municipios.json'), getJson('data/meta.json')]).then(([i, m]) => {
  idx = i; meta = m;
  $('sources').textContent = `Preços da ANP de ${fmt(m.prices_from)} a ${fmt(m.prices_to)}; fiscalizações até ${fmt(m.inspections_to)}; análises de qualidade (PMQC) até ${fmt(m.pmqc_to)}.`;
}).catch(() => { $('status').textContent = 'Não foi possível carregar os dados.'; });
