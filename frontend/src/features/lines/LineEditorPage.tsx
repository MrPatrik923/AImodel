import { useEffect, useMemo, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { Direction } from '../../api/types';
import { useAuth } from '../../auth/AuthProvider';
import { LineEditor } from './LineEditor';
import type { NormalizedPoint } from './lineGeometry';

export function LineEditorPage() {
  const { cameraId = '' } = useParams();
  const { user } = useAuth();
  const readOnly = user?.role === 'viewer';
  const queryClient = useQueryClient();
  const cameraQuery = useQuery({ queryKey: ['camera', cameraId], queryFn: () => api.camera(cameraId), enabled: Boolean(cameraId) });
  const linesQuery = useQuery({ queryKey: ['lines', cameraId], queryFn: () => api.lines(cameraId), enabled: Boolean(cameraId) });
  const [imageUrl, setImageUrl] = useState<string | null>(null);
  const [selectedId, setSelectedId] = useState('new');
  const [name, setName] = useState('Контрольная линия');
  const [directions, setDirections] = useState<Direction[]>(['a_to_b', 'b_to_a']);
  const [deadBand, setDeadBand] = useState(3);
  const [confirmations, setConfirmations] = useState(2);
  const [cooldown, setCooldown] = useState(1);
  const selectedLine = useMemo(
    () => linesQuery.data?.items.find((line) => line.id === selectedId),
    [linesQuery.data, selectedId],
  );

  useEffect(() => {
    let active = true;
    let objectUrl: string | null = null;
    api.snapshot(cameraId)
      .then((blob) => {
        objectUrl = URL.createObjectURL(blob);
        if (active) setImageUrl(objectUrl);
        else URL.revokeObjectURL(objectUrl);
      })
      .catch(() => { if (active) setImageUrl(null); });
    return () => {
      active = false;
      if (objectUrl) URL.revokeObjectURL(objectUrl);
    };
  }, [cameraId]);

  useEffect(() => {
    if (!selectedLine) {
      setName('Контрольная линия');
      setDirections(['a_to_b', 'b_to_a']);
      setDeadBand(3);
      setConfirmations(2);
      setCooldown(1);
      return;
    }
    setName(selectedLine.name);
    setDirections(selectedLine.enabled_directions);
    setDeadBand(selectedLine.dead_band_px);
    setConfirmations(selectedLine.confirmation_observations);
    setCooldown(selectedLine.cooldown_seconds);
  }, [selectedLine]);

  const saveLine = useMutation({
    mutationFn: async ({ start, end }: { start: NormalizedPoint; end: NormalizedPoint }) => {
      const payload = {
        name: name.trim(),
        start_normalized: start,
        end_normalized: end,
        enabled_directions: directions,
        dead_band_px: deadBand,
        confirmation_observations: confirmations,
        cooldown_seconds: cooldown,
      };
      return selectedLine
        ? api.updateLine(cameraId, selectedLine.id, payload)
        : api.createLine(cameraId, payload);
    },
    onSuccess: async (line) => {
      await queryClient.invalidateQueries({ queryKey: ['lines', cameraId] });
      setSelectedId(line.id);
    },
  });

  function toggleDirection(direction: Direction) {
    setDirections((current) => current.includes(direction)
      ? current.filter((value) => value !== direction)
      : [...current, direction]);
  }

  if (cameraQuery.isLoading || linesQuery.isLoading) return <div className="panel">Загрузка камеры…</div>;
  if (cameraQuery.isError) return <div className="error-panel">{cameraQuery.error.message}</div>;

  return (
    <section>
      <div className="page-heading">
        <div><div className="eyebrow">Настройка зоны</div><h1>{cameraQuery.data?.name ?? "Камера"}</h1><p className="muted">Виртуальная линия задаётся двумя точками в относительных координатах кадра.</p></div>
        <Link className="button button-quiet" to="/cameras">К списку камер</Link>
      </div>
      {linesQuery.isError && <div className="error-panel">{linesQuery.error.message}</div>}
      <div className="editor-layout">
        <div className="panel">
          <div className="panel-heading"><h2>Положение линии</h2><select aria-label="Выбрать линию" value={selectedId} onChange={(event) => setSelectedId(event.target.value)}><option value="new">Новая линия</option>{linesQuery.data?.items.map((line) => <option key={line.id} value={line.id}>{line.name}</option>)}</select></div>
          <LineEditor
            key={selectedId}
            imageUrl={imageUrl}
            initialStart={selectedLine?.start_normalized}
            initialEnd={selectedLine?.end_normalized}
            saving={saveLine.isPending}
            readOnly={readOnly}
            onSave={(start, end) => saveLine.mutate({ start, end })}
          />
          {saveLine.isError && <p className="error-message" role="alert">{saveLine.error.message}</p>}
          {saveLine.isSuccess && <p className="success-message">Линия сохранена.</p>}
        </div>
        <aside className="panel settings-panel">
          <h2>{readOnly ? 'Параметры линии' : 'Параметры'}</h2>
          <label className="field-label" htmlFor="line-name">Название линии</label>
          <input id="line-name" value={name} onChange={(event) => setName(event.target.value)} maxLength={120} disabled={readOnly} />
          <span className="field-label">Учитываемые направления</span>
          <label className="check-row"><input type="checkbox" checked={directions.includes('a_to_b')} onChange={() => toggleDirection('a_to_b')} disabled={readOnly} /> A → B</label>
          <label className="check-row"><input type="checkbox" checked={directions.includes('b_to_a')} onChange={() => toggleDirection('b_to_a')} disabled={readOnly} /> B → A</label>
          <label className="field-label" htmlFor="dead-band">Полоса нечувствительности, px</label>
          <input id="dead-band" type="number" min="0" max="200" value={deadBand} onChange={(event) => setDeadBand(Number(event.target.value))} disabled={readOnly} />
          <label className="field-label" htmlFor="confirmations">Наблюдений для подтверждения</label>
          <input id="confirmations" type="number" min="2" max="30" value={confirmations} onChange={(event) => setConfirmations(Number(event.target.value))} disabled={readOnly} />
          <label className="field-label" htmlFor="cooldown">Cooldown, секунды</label>
          <input id="cooldown" type="number" min="0" max="3600" step="0.1" value={cooldown} onChange={(event) => setCooldown(Number(event.target.value))} disabled={readOnly} />
          <p className="muted small">Изменение полосы нечувствительности зависит от разрешения исходного кадра. Подберите значение по видео камеры.</p>
        </aside>
      </div>
    </section>
  );
}
