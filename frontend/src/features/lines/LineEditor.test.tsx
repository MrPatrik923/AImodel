import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { LineEditor } from './LineEditor';

function mockSvgRect(svg: SVGSVGElement) {
  vi.spyOn(svg, 'getBoundingClientRect').mockReturnValue({
    left: 100, top: 50, width: 400, height: 200,
    right: 500, bottom: 250, x: 100, y: 50, toJSON: () => ({}),
  });
}

describe('LineEditor', () => {
  it('captures two normalized points and calls onSave', () => {
    const onSave = vi.fn();
    render(<LineEditor imageUrl="/test-frame.jpg" onSave={onSave} />);
    const svg = screen.getByRole('img', { name: 'Поле настройки виртуальной линии' });
    mockSvgRect(svg);
    fireEvent.pointerDown(svg, { clientX: 200, clientY: 100 });
    fireEvent.pointerDown(svg, { clientX: 400, clientY: 200 });
    fireEvent.click(screen.getByRole('button', { name: 'Сохранить линию' }));
    expect(onSave).toHaveBeenCalledWith([0.25, 0.25], [0.75, 0.75]);
  });

  it('does not save a line until both endpoints are selected', () => {
    const onSave = vi.fn();
    render(<LineEditor imageUrl={null} onSave={onSave} />);
    expect(screen.getByRole('button', { name: 'Сохранить линию' })).toBeDisabled();
    expect(screen.getByText(/Кадр камеры недоступен/)).toBeInTheDocument();
    expect(onSave).not.toHaveBeenCalled();
  });

  it('does not allow a viewer to change the line', () => {
    const onSave = vi.fn();
    render(<LineEditor imageUrl="/test-frame.jpg" onSave={onSave} readOnly />);
    expect(screen.queryByRole('button', { name: 'Сохранить линию' })).not.toBeInTheDocument();
    expect(screen.getByText(/Режим просмотра/)).toBeInTheDocument();
  });
});
