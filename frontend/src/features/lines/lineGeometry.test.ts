import { describe, expect, it } from 'vitest';
import { toCanvasPoint, toNormalizedPoint, validateLine } from './lineGeometry';

describe('normalized line geometry', () => {
  it('converts pointer coordinates into clamped normalized coordinates', () => {
    expect(toNormalizedPoint(150, 100, { left: 50, top: 50, width: 200, height: 100 })).toEqual([0.5, 0.5]);
    expect(toNormalizedPoint(-10, 300, { left: 50, top: 50, width: 200, height: 100 })).toEqual([0, 1]);
  });

  it('scales normalized points on a resized preview without changing storage coordinates', () => {
    const stored: [number, number] = [0.25, 0.75];
    expect(toCanvasPoint(stored, { width: 800, height: 400 })).toEqual({ x: 200, y: 300 });
    expect(toCanvasPoint(stored, { width: 400, height: 200 })).toEqual({ x: 100, y: 150 });
    expect(stored).toEqual([0.25, 0.75]);
  });

  it('rejects missing points and a zero-length segment', () => {
    expect(validateLine(null, null)).toContain('две точки');
    expect(validateLine([0.5, 0.5], [0.5, 0.5])).toContain('различаться');
    expect(validateLine([0.1, 0.1], [0.9, 0.9])).toBeNull();
  });
});
