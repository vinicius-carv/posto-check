const norm = (s) => s.normalize('NFD').replace(/\p{M}/gu, '').toLowerCase();

export function search(q, idx) {
  const words = norm(q).split(/\s+/).filter(Boolean);
  if (!words.length) return [];
  return idx
    .filter((m) => {
      const hay = norm(`${m.municipio} ${m.uf}`);
      return words.every((w) => hay.includes(w));
    })
    .sort((a, b) => b.n_stations - a.n_stations)
    .slice(0, 20);
}
