import { fireEvent, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { renderWithProviders } from '~/__tests__/render';
import { LocationRow } from './location-row';

const option = { value: 'router_one', label: 'Router One', data: { description: 'First router' } };
const card = () => screen.getByRole('checkbox', { name: 'Router One' });

describe('LocationRow', () => {
  it('toggles by click and by keyboard, once for a held key', () => {
    const onChange = vi.fn();
    renderWithProviders(
      <LocationRow option={option} isChecked={false} onChange={onChange} hasError={false} />,
    );
    expect(card()).not.toBeChecked();
    fireEvent.click(card());
    fireEvent.keyDown(card(), { key: ' ' });
    fireEvent.keyDown(card(), { key: ' ', repeat: true });
    fireEvent.keyDown(card(), { key: 'Enter' });
    expect(onChange).toHaveBeenCalledTimes(3);
    expect(onChange).toHaveBeenLastCalledWith('add', option);
  });

  // The location of a portal's member that can't be queried now.
  it('cannot be selected while unavailable, but can be unselected', async () => {
    const onChange = vi.fn();
    const down = { ...option, isDisabled: true, tags: ['Unavailable'] };
    const { rerender } = renderWithProviders(
      <LocationRow option={down} isChecked={false} onChange={onChange} hasError={false} />,
    );
    expect(card()).toHaveAttribute('aria-disabled', 'true');
    expect(card()).toHaveAccessibleDescription('Unavailable · First router');
    fireEvent.click(card());
    fireEvent.keyDown(card(), { key: ' ' });
    expect(onChange).not.toHaveBeenCalled();

    rerender(<LocationRow option={down} isChecked onChange={onChange} hasError={false} />);
    fireEvent.click(card());
    expect(onChange).toHaveBeenCalledWith('remove', down);
  });
});
