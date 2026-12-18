export type NormalizedPoint = [number, number];
export type ScreenPoint = { x: number; y: number };
export type Rect = { left: number; top: number; width: number; height: number };

export function toNormalizedPoint(clientX: number, clientY: number, rect: Rect): NormalizedPoint {
  if (rect.width <= 0 || rect.height <= 0) {
    throw new Error('Preview dimensions must be positive');
  }
  const x = Math.min(1, Math.max(0, (clientX - rect.left) / rect.width));
  const y = Math.min(1, Math.max(0, (clientY - rect.top) / rect.height));
  return [x, y];
}

export function toCanvasPoint(point: NormalizedPoint, rect: Pick<Rect, 'width' | 'height'>): ScreenPoint {
  return { x: point[0] * rect.width, y: point[1] * rect.height };
}

export function validateLine(start: NormalizedPoint | null, end: NormalizedPoint | null): string | null {
  if (!start || !end) return 'Укажите две точки линии.';
  if (start[0] === end[0] && start[1] === end[1]) return 'Концы линии должны различаться.';
  if (![...start, ...end].every((value) => Number.isFinite(value) && value >= 0 && value <= 1)) {
    return 'Координаты должны находиться в пределах кадра.';
  }
  return null;
}
