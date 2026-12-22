import { FormProvider, useForm } from 'react-hook-form';
import { describe, expect, it, vi } from 'vitest';
import { renderWithProviders } from '~/__tests__/render';
import type { DirectiveVariable } from '~/types';
import { QueryVariable } from './query-variables';

const base = { id: 'v', name: 'V', required: false, options: [] };

const Field = ({ variable }: { variable: DirectiveVariable }) => (
  <FormProvider {...useForm()}>
    <QueryVariable variable={variable} onChange={vi.fn()} />
  </FormProvider>
);

function renderInput(variable: Partial<DirectiveVariable>): HTMLInputElement {
  renderWithProviders(<Field variable={{ ...base, ...variable }} />);
  return document.querySelector('input[name="queryVariables.v"]') as HTMLInputElement;
}

describe('QueryVariable', () => {
  it.each([
    ['the range of a number', { type: 'int', min: 1, max: 65535 }, '1 – 65535'],
    ['the minimum of a number without a maximum', { type: 'int', min: 5 }, '≥ 5'],
    [
      'the description of a number, not its range',
      { type: 'int', min: 1, description: 'TCP port' },
      'TCP port',
    ],
    ['the description of a text', { type: 'text', description: 'Such as eth0' }, 'Such as eth0'],
  ] as [string, Partial<DirectiveVariable>, string][])('hints at %s', (_, variable, hint) => {
    expect(renderInput(variable)).toHaveAttribute('placeholder', hint);
  });

  it('has no hint for a text without a description', () => {
    expect(renderInput({ type: 'text', description: null })).not.toHaveAttribute('placeholder');
  });

  // The iOS numeric keypad has no minus key.
  it.each([
    [{ type: 'int', min: 0 }, 'numeric'],
    [{ type: 'int', min: -10 }, 'text'],
    [{ type: 'text' }, 'text'],
  ] as [Partial<DirectiveVariable>, string][])('gives %j the %s keyboard', (variable, mode) => {
    expect(renderInput(variable)).toHaveAttribute('inputmode', mode);
  });
});
