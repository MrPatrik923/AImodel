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

export function EventLogPage() {
  const [search, setSearch] = useSearchParams();
  const camerasQuery = useQuery({ queryKey: ['cameras'], queryFn: () => api.cameras() });
  const params = useMemo(() => new URLSearchParams(search), [search]);
  const eventsQuery = useQuery({
    queryKey: ['events', params.toString()],
    queryFn: () => api.events(params),
  });

  function updateFilter(key: string, value: string) {
    const next = new URLSearchParams(search);
    if (value) next.set(key, value);
    else next.delete(key);
    next.delete('offset');
    setSearch(next);
  }

  return (
    <section>
      <div className="page-heading">
        <div><div className="eyebrow">История пересечений</div><h1>Журнал событий</h1><p className="muted">Время события и время его подтверждения отображаются отдельно.</p></div>
      </div>
      <div className="panel filter-panel">
        <label className="filter-field"><span>Камера</span><select value={search.get('camera_id') ?? ''} onChange={(event) => updateFilter('camera_id', event.target.value)}><option value="">Все камеры</option>{camerasQuery.data?.items.map((camera) => <option key={camera.id} value={camera.id}>{camera.name}</option>)}</select></label>
        <label className="filter-field"><span>Направление</span><select value={search.get('direction') ?? ''} onChange={(event) => updateFilter('direction', event.target.value)}><option value="">Оба направления</option><option value="a_to_b">A → B</option><option value="b_to_a">B → A</option></select></label>
        <label className="filter-field"><span>С</span><input type="datetime-local" value={toDateTimeLocalValue(search.get('crossed_from'))} onChange={(event) => updateFilter('crossed_from', event.target.value ? new Date(event.target.value).toISOString() : '')} /></label>
        <label className="filter-field"><span>По</span><input type="datetime-local" value={toDateTimeLocalValue(search.get('crossed_to'))} onChange={(event) => updateFilter('crossed_to', event.target.value ? new Date(event.target.value).toISOString() : '')} /></label>
        <button className="button button-quiet" onClick={() => setSearch({})}>Сбросить</button>
      </div>
      {eventsQuery.isLoading && <div className="panel">Загрузка журнала…</div>}
      {eventsQuery.isError && <div className="error-panel">{eventsQuery.error.message}</div>}
      <div className="panel table-panel">
        <div className="table-meta">Найдено событий: {eventsQuery.data?.total ?? '—'}</div>
        <div className="table-scroll"><table>
          <thead><tr><th>Время пересечения</th><th>Подтверждено</th><th>Камера</th><th>Линия</th><th>Направление</th><th>Confidence</th></tr></thead>
          <tbody>
            {eventsQuery.data?.items.map((event) => (
              <tr key={event.event_id}>
                <td>{new Date(event.crossed_at).toLocaleString()}</td>
                <td>{new Date(event.confirmed_at).toLocaleString()}</td>
                <td><code>{event.camera_id.slice(0, 8)}</code></td>
                <td><code>{event.line_id.slice(0, 8)}</code></td>
                <td>{event.direction === 'a_to_b' ? 'A → B' : 'B → A'}</td>
                <td>{(event.confidence * 100).toFixed(0)}%</td>
              </tr>
            ))}
          </tbody>
        </table></div>
        {eventsQuery.data?.items.length === 0 && <div className="empty-panel">Событий по заданным фильтрам нет.</div>}
      </div>
    </section>
  );
}
