import { useQuery } from '@tanstack/react-query';
import { ApiError, api } from '../../api/client';

export function ModelVersionsPage() {
  const modelsQuery = useQuery({
    queryKey: ['model-versions'],
    queryFn: () => api.models(),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 1,
  });

  return (
    <section>
      <div className="page-heading"><div><div className="eyebrow">ML lifecycle</div><h1>Версии моделей</h1><p className="muted">Список checkpoint и результаты контроля качества.</p></div></div>
      {modelsQuery.isLoading && <div className="panel">Загрузка реестра моделей…</div>}
      {modelsQuery.isError && !(modelsQuery.error instanceof ApiError && modelsQuery.error.status === 404) && <div className="error-panel">{modelsQuery.error.message}</div>}
      {(modelsQuery.data?.items.length === 0 || (modelsQuery.error instanceof ApiError && modelsQuery.error.status === 404)) && (
        <div className="empty-panel">
          <h2>Реестр моделей ещё не подключён</h2>
          <p>Пока нет зарегистрированных версий. Активация модели будет доступна после реализации API реестра, проверки лицензии и прохождения event-level quality gate.</p>
        </div>
      )}
      {modelsQuery.data?.items.map((model) => (
        <article key={model.version_id} className="model-row">
          <div><strong>{model.architecture} · {model.version}</strong><small>{model.sha256.slice(0, 16)}…</small></div>
          <span>{model.evaluation_status}</span>
          {model.is_active && <span className="state-pill state-online">Активна</span>}
        </article>
      ))}
    </section>
  );
}
