import { describe, expect, it } from 'vitest';
import { renderWithProviders } from '~/__tests__/render';
import { FormattedError } from './formatted-error';

function render(message: string, keywords: string[]) {
  const { container } = renderWithProviders(
    <FormattedError message={message} keywords={keywords} />,
  );
  const bold = Array.from(container.querySelectorAll('strong'), e => e.textContent);
  return { text: container.textContent, bold };
}

describe('FormattedError', () => {
  it('emphasizes the keywords in the message', () => {
    const message = 'Error connecting to Router One: timed out';
    expect(render(message, ['Router One', 'timed out'])).toEqual({
      text: message,
      bold: ['Router One', 'timed out'],
    });
  });

  // The server returns the value it refused as a keyword.
  it.each(['eth[', '(', '*', 'a\\', '65000:1|2', '^65000_.*$', '$&'])(
    'shows a message whose keyword is %j',
    keyword => {
      const message = `'${keyword}' is not an allowed value for 'iface'`;
      expect(render(message, [keyword, 'iface'])).toEqual({
        text: message,
        bold: [keyword, 'iface'],
      });
    },
  );

  it('matches a keyword literally', () => {
    expect(render('eth0 is not e.h0', ['e.h0']).bold).toEqual(['e.h0']);
  });

  it('shows the whole message without keywords, or with an empty one', () => {
    expect(render('Something went wrong.', [])).toEqual({
      text: 'Something went wrong.',
      bold: [],
    });
    expect(render('Something went wrong.', [''])).toEqual({
      text: 'Something went wrong.',
      bold: [],
    });
  });
});
