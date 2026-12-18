import { useState } from 'react';
import { Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, ApiError } from '../../api/client';
import type { Camera, CameraRuntimeStatus } from '../../api/types';
import { useAuth } from '../../auth/AuthProvider';

function StatePill({ state }: { state: CameraRuntimeStatus['state'] }) {
  const labels: Record<CameraRuntimeStatus['state'], string> = {
    connecting: 'Подключение', online: 'В сети', degraded: 'Проблемы',
    offline: 'Недоступна', stopped: 'Остановлена', stopping: 'Остановка',
  };
  return <span className={`state-pill state-${state}`}>{labels[state]}</span>;
}

function CameraCard({ camera }: { camera: Camera }) {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const statusQuery = useQuery({
    queryKey: ['camera-status', camera.id],
    queryFn: () => api.cameraStatus(camera.id),
    refetchInterval: 5_000,
  });
  const start = useMutation({
    mutationFn: () => api.startCamera(camera.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['camera-status', camera.id] }),
  });
  const stop = useMutation({
    mutationFn: () => api.stopCamera(camera.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['camera-status', camera.id] }),
  });
  const state = statusQuery.data?.state ?? 'stopped';
  const busy = start.isPending || stop.isPending;
  const error = start.error ?? stop.error;

  return (
    <article className="camera-card">
      <div className="camera-card-heading">
        <div><h2>{camera.name}</h2><p className="muted small">{camera.source_display}</p></div>
        <StatePill state={statusQuery.data?.state ?? 'stopped'} />
      </div>
      <div className="camera-metrics">
        <div><strong>{statusQuery.data?.fps.toFixed(1) ?? '—'}</strong><span>FPS</span></div>
        <div><strong>{statusQuery.data?.dropped_frames ?? 0}</strong><span>Пропущено кадров</span></div>
        <div><strong>{statusQuery.data?.reconnect_count ?? 0}</strong><span>Переподключения</span></div>
      </div>
      {statusQuery.data?.last_error && <p className="warning-message">Последняя ошибка: {statusQuery.data.last_error}</p>}
      {error && <p className="error-message" role="alert">{error instanceof ApiError ? error.message : 'Ошибка управления камерой'}</p>}
      <div className="card-actions">
        {user?.role !== 'viewer' && <Link className="button button-secondary" to={`/cameras/${camera.id}/lines`}>Настроить линию</Link>}
        {user?.role !== 'viewer' && (state === 'online' || state === 'connecting' || state === 'degraded' ? (
          <button className="button button-quiet" disabled={busy} onClick={() => stop.mutate()}>Остановить</button>
        ) : (
          <button className="button button-primary" disabled={busy || !camera.is_active} onClick={() => start.mutate()}>
            {busy ? 'Запуск…' : 'Запустить'}
          </button>
        ))}
      </div>
    </article>
  );
}

export function CameraListPage() {
  const { user } = useAuth();
  const queryClient = useQueryClient();
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState('');
  const [sourceUri, setSourceUri] = useState('');
  const [formError, setFormError] = useState<string | null>(null);
  const camerasQuery = useQuery({ queryKey: ['cameras'], queryFn: () => api.cameras() });
  const createCamera = useMutation({
    mutationFn: () => api.createCamera({ name: name.trim(), source_uri: sourceUri.trim() }),
    onSuccess: () => {
      setName(''); setSourceUri(''); setShowCreate(false); setFormError(null);
      queryClient.invalidateQueries({ queryKey: ['cameras'] });
    },
    onError: (reason) => setFormError(reason instanceof Error ? reason.message : 'Не удалось добавить камеру'),
  });

  return (
    <section>
      <div className="page-heading">
        <div><div className="eyebrow">Видеоисточники</div><h1>Камеры</h1><p className="muted">Состояние подключений и обработка кадров.</p></div>
        {user?.role !== 'viewer' && <button className="button button-primary" onClick={() => setShowCreate((value) => !value)}>Добавить камеру</button>}
      </div>
      {showCreate && (
        <form className="panel create-camera-form" onSubmit={(event) => { event.preventDefault(); createCamera.mutate(); }}>
          <h2>Новый видеоисточник</h2>
          <label className="field-label" htmlFor="camera-name">Название</label>
          <input id="camera-name" value={name} onChange={(event) => setName(event.target.value)} required maxLength={120} />
          <label className="field-label" htmlFor="camera-uri">RTSP/RTSPS адрес</label>
          <input id="camera-uri" value={sourceUri} onChange={(event) => setSourceUri(event.target.value)} required type="text" inputMode="url" placeholder="rtsp://camera.local/live" />
          <p className="muted small">Пароль и токены хранятся на сервере в зашифрованном виде и не возвращаются браузеру.</p>
          {formError && <p className="error-message" role="alert">{formError}</p>}
          <div className="card-actions"><button className="button button-primary" disabled={createCamera.isPending}>Сохранить</button><button type="button" className="button button-quiet" onClick={() => setShowCreate(false)}>Отмена</button></div>
        </form>
      )}
      {camerasQuery.isLoading && <div className="panel">Загрузка камер…</div>}
      {camerasQuery.isError && <div className="error-panel">{camerasQuery.error.message}</div>}
      {camerasQuery.data?.items.length === 0 && <div className="empty-panel">Камеры ещё не добавлены.</div>}
      <div className="camera-grid">{camerasQuery.data?.items.map((camera) => <CameraCard key={camera.id} camera={camera} />)}</div>
    </section>
  );
}
