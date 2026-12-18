import { useMemo } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useSearchParams } from 'react-router-dom';
import { api } from '../../api/client';

function toDateTimeLocalValue(value: string | null): string {
  if (!value) return '';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return '';
  const pad = (part: number) => String(part).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export function StatsPage() {
  const [search, setSearch] = useSearchParams();
  const params = useMemo(() => new URLSearchParams(search), [search]);
  const statsQuery = useQuery({ queryKey: ['stats', params.toString()], queryFn: () => api.stats(params) });

  function update(key: string, value: string) {
    const next = new URLSearchParams(search);
    if (value) next.set(key, value);
    else next.delete(key);
    setSearch(next);
  }

  const total = statsQuery.data?.total ?? 0;
  const aShare = total ? (statsQuery.data!.a_to_b / total) * 100 : 0;
  const bShare = total ? (statsQuery.data!.b_to_a / total) * 100 : 0;

  return (
    <section>
      <div className="page-heading"><div><div className="eyebrow">Аналитика</div><h1>Статистика пересечений</h1><p className="muted">Количество подтверждённых событий по направлениям.</p></div></div>
      <div className="panel filter-panel compact-filter">
        <label className="filter-field"><span>С</span><input type="datetime-local" value={toDateTimeLocalValue(search.get('crossed_from'))} onChange={(event) => update('crossed_from', event.target.value ? new Date(event.target.value).toISOString() : '')} /></label>
        <label className="filter-field"><span>По</span><input type="datetime-local" value={toDateTimeLocalValue(search.get('crossed_to'))} onChange={(event) => update('crossed_to', event.target.value ? new Date(event.target.value).toISOString() : '')} /></label>
        <button className="button button-quiet" onClick={() => setSearch({})}>Сбросить</button>
      </div>
      {statsQuery.isError && <div className="error-panel">{statsQuery.error.message}</div>}
      <div className="stats-grid">
        <article className="stat-card"><span>Всего пересечений</span><strong>{statsQuery.isLoading ? '…' : total.toLocaleString()}</strong><small>За выбранный период</small></article>
        <article className="stat-card"><span>Направление A → B</span><strong>{statsQuery.data?.a_to_b.toLocaleString() ?? '—'}</strong><small>{aShare.toFixed(1)}% от общего числа</small></article>
        <article className="stat-card"><span>Направление B → A</span><strong>{statsQuery.data?.b_to_a.toLocaleString() ?? '—'}</strong><small>{bShare.toFixed(1)}% от общего числа</small></article>
      </div>
      <div className="panel distribution-panel">
        <h2>Распределение по направлениям</h2>
        <div className="distribution-bar" role="img" aria-label={`A to B ${aShare.toFixed(1)} percent, B to A ${bShare.toFixed(1)} percent`}>
          <div className="bar-a" style={{ width: `${aShare}%` }} />
          <div className="bar-b" style={{ width: `${bShare}%` }} />
        </div>
        <div className="distribution-legend"><span>A → B</span><span>B → A</span></div>
      </div>
    </section>
  );
}
