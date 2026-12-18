import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { ApiError, api } from '../../api/client';
import { useAuth } from '../../auth/AuthProvider';

export function ModelVersionsPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const modelsQuery = useQuery({
    queryKey: ['model-versions'],
    queryFn: () => api.models(),
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 1,
  });
  const activate = useMutation({
    mutationFn: (versionId: string) => api.activateModel(versionId),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['model-versions'] }),
  });
  const rollback = useMutation({
    mutationFn: () => api.rollbackModel(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['model-versions'] }),
  });
  const admin = user?.role === 'admin';
  const actionError = activate.error ?? rollback.error;

  return (
    <section>
      <div className="page-heading">
        <div><div className="eyebrow">ML lifecycle</div><h1>Версии моделей</h1><p className="muted">Checkpoint, происхождение, лицензии и результаты контроля качества.</p></div>
        {admin && <button className="button button-secondary" onClick={() => rollback.mutate()} disabled={rollback.isPending || !modelsQuery.data?.items.some((item) => item.is_active)}>{rollback.isPending ? 'Откат…' : 'Откатить версию'}</button>}
      </div>
      {modelsQuery.isLoading && <div className="panel">Загрузка реестра моделей…</div>}
      {modelsQuery.isError && !(modelsQuery.error instanceof ApiError && modelsQuery.error.status === 404) && <div className="error-panel">{modelsQuery.error.message}</div>}
      {actionError && <div className="error-panel" role="alert">{actionError.message}</div>}
      {(modelsQuery.data?.items.length === 0 || (modelsQuery.error instanceof ApiError && modelsQuery.error.status === 404)) && (
        <div className="empty-panel">
          <h2>Пока нет зарегистрированных моделей</h2>
          <p>Перед активацией checkpoint нужно зарегистрировать manifest, SHA-256, сведения о лицензиях и отчёт оценки с пройденным event-level quality gate и smoke-test.</p>
        </div>
      )}
      {modelsQuery.data?.items.map((model) => (
        <article key={model.version_id} className="model-row model-row-expanded">
          <div className="model-details">
            <strong>{model.model_id} · {model.version}</strong>
            <small>{model.architecture} · SHA-256: {model.sha256.slice(0, 20)}…</small>
            <small>Код: {model.code_license} · Веса: {model.weights_license}</small>
            <small>Датасеты: {model.dataset_versions.length ? model.dataset_versions.join(', ') : 'не указаны'}</small>
          </div>
          <span className={`state-pill ${model.evaluation_status === 'passed' ? 'state-online' : model.evaluation_status === 'failed' ? 'state-offline' : 'state-connecting'}`}>{model.evaluation_status === 'passed' ? 'Проверена' : model.evaluation_status === 'failed' ? 'Не прошла оценку' : 'Ожидает проверки'}</span>
          {model.is_active ? <span className="state-pill state-online">Активна</span> : admin && (
            <button className="button button-primary" disabled={activate.isPending || model.evaluation_status !== 'passed'} onClick={() => activate.mutate(model.version_id)}>{activate.isPending ? 'Активация…' : 'Активировать'}</button>
          )}
        </article>
      ))}
    </section>
  );
}
