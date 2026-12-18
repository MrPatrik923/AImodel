import { useRef, useState } from 'react';
import type { PointerEvent } from 'react';
import type { NormalizedPoint } from './lineGeometry';
import { toNormalizedPoint, validateLine } from './lineGeometry';

type Props = {
  imageUrl: string | null;
  initialStart?: NormalizedPoint;
  initialEnd?: NormalizedPoint;
  onSave: (start: NormalizedPoint, end: NormalizedPoint) => void;
  saving?: boolean;
  readOnly?: boolean;
};

export function LineEditor({ imageUrl, initialStart, initialEnd, onSave, saving = false, readOnly = false }: Props) {
  const imageRef = useRef<HTMLImageElement>(null);
  const [start, setStart] = useState<NormalizedPoint | null>(initialStart ?? null);
  const [end, setEnd] = useState<NormalizedPoint | null>(initialEnd ?? null);
  const [error, setError] = useState<string | null>(null);

  function handlePointer(event: PointerEvent<SVGSVGElement>) {
    const rect = event.currentTarget.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    const point = toNormalizedPoint(event.clientX, event.clientY, rect);
    if (!start || (start && end)) {
      setStart(point);
      setEnd(null);
      setError(null);
    } else {
      setEnd(point);
      setError(null);
    }
  }

  function save() {
    const validation = validateLine(start, end);
    setError(validation);
    if (validation || !start || !end) return;
    onSave(start, end);
  }

  return (
    <div className="line-editor">
      <div className="preview-wrap">
        {imageUrl ? (
          <>
            <img ref={imageRef} src={imageUrl} alt="Текущий кадр камеры" className="preview-image" />
            <svg
              className="line-overlay"
              role="img"
              aria-label="Поле настройки виртуальной линии"
              onPointerDown={readOnly ? undefined : handlePointer}
              viewBox="0 0 1000 1000"
              preserveAspectRatio="none"
            >
              {start && end && (
                <line
                  x1={start[0] * 1000} y1={start[1] * 1000}
                  x2={end[0] * 1000} y2={end[1] * 1000}
                  stroke="#f5a524" strokeWidth="5" vectorEffect="non-scaling-stroke"
                />
              )}
              {start && <circle cx={start[0] * 1000} cy={start[1] * 1000} r="11" fill="#2dd4bf" />}
              {end && <circle cx={end[0] * 1000} cy={end[1] * 1000} r="11" fill="#f5a524" />}
            </svg>
          </>
        ) : (
          <div className="preview-unavailable">Кадр камеры недоступен. Запустите видеопоток для настройки по изображению.</div>
        )}
      </div>
      <div className="editor-help">
        <span className="point-legend"><i className="dot dot-start" /> Точка A</span>
        <span className="point-legend"><i className="dot dot-end" /> Точка B</span>
        <span className="muted small">{readOnly ? 'Режим просмотра: изменение линии недоступно.' : 'Нажмите на кадр дважды. При повторном первом нажатии линия строится заново.'}</span>
      </div>
      <div className="coordinate-row">
        <div><strong>A</strong><code>{start ? `${start[0].toFixed(4)}, ${start[1].toFixed(4)}` : 'не задана'}</code></div>
        <div><strong>B</strong><code>{end ? `${end[0].toFixed(4)}, ${end[1].toFixed(4)}` : 'не задана'}</code></div>
      </div>
      {error && <p className="error-message" role="alert">{error}</p>}
      <div className="card-actions">
        {!readOnly && <button className="button button-secondary" onClick={() => { setStart(null); setEnd(null); setError(null); }}>Очистить линию</button>}
        {!readOnly && <button className="button button-primary" onClick={save} disabled={saving || !start || !end}>
          {saving ? 'Сохранение…' : 'Сохранить линию'}
        </button>}
      </div>
    </div>
  );
}
