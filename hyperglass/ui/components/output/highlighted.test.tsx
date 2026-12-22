import { describe, expect, it, vi } from 'vitest';
import { renderWithProviders } from '~/__tests__/render';
import type { Highlight } from '~/types';
import { Highlighted } from './highlighted';

const TEXT = 'via 192.0.2.1 valid, via 192.0.2.2 invalid';

function render(...patterns: string[]) {
  const configs = patterns.map(pattern => ({ pattern, label: null, color: 'primary' }));
  const { container } = renderWithProviders(
    <pre>
      <Highlighted patterns={configs as Highlight[]}>{TEXT}</Highlighted>
    </pre>,
  );
  const pre = container.querySelector('pre');
  return {
    text: pre?.textContent,
    marked: Array.from(pre?.querySelectorAll('span') ?? []).map(e => e.textContent),
  };
}

describe('Highlighted', () => {
  it('keeps the text when a pattern has capturing groups', () => {
    const { text, marked } = render('via (192)\\.(0)');
    expect(text).toBe(TEXT);
    expect(marked).toEqual(['via 192.0', 'via 192.0']);
  });

  it('applies several patterns', () => {
    const { text, marked } = render('192\\.0\\.2\\.1', '\\bvalid');
    expect(text).toBe(TEXT);
    expect(marked).toEqual(['192.0.2.1', 'valid']);
  });

  it('skips a pattern JavaScript does not accept, and applies the others', () => {
    const error = vi.spyOn(console, 'error').mockImplementation(() => undefined);
    const { text, marked } = render('(?P<ip>192)', '\\bvalid');
    expect(text).toBe(TEXT);
    expect(marked).toEqual(['valid']);
    expect(error).toHaveBeenCalled();
    error.mockRestore();
  });

  it('ignores empty matches', () => {
    expect(render('x*').text).toBe(TEXT);
  });
});
