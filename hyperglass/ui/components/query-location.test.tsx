import { act, fireEvent, screen, within } from '@testing-library/react';
import { FormProvider, useForm } from 'react-hook-form';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { makeMember } from '~/__tests__/members';
import { makeConfig, renderWithProviders } from '~/__tests__/render';
import { useFormState } from '~/hooks';
import { QueryLocation } from './query-location';

import type { DeviceGroup, FormData, Member } from '~/types';

const onChange = vi.fn();

const Field = (): JSX.Element => (
  <FormProvider {...useForm<FormData>()}>
    <QueryLocation label="Location" onChange={onChange} />
  </FormProvider>
);

function renderMembers(members: Member[]) {
  const devices = members.flatMap(member => member.devices as DeviceGroup[]);
  return renderWithProviders(<Field />, { config: { ...makeConfig(), devices } });
}

/** A member with one location in each of its own groups. */
function withGroups(id: string, groups: string[]): Member {
  const member = makeMember(id);
  const [{ locations }] = member.devices;
  const devices = groups.map(group => ({
    group: `${member.name} / ${group}`,
    locations: [{ ...locations[0], id: `${id}:${group}`, name: `${id} ${group}` }],
  }));
  return { ...member, devices } as Member;
}

function select(ids: string[]) {
  act(() => {
    const { form, selections } = useFormState.getState();
    const queryLocation = ids.map(value => ({ value, label: value }));
    useFormState.setState({
      form: { ...form, queryLocation: ids },
      selections: { ...selections, queryLocation },
    });
  });
}

const all = (name: string) => screen.getByRole('checkbox', { name });
const selected = () => useFormState.getState().selections.queryLocation.map(o => o.value);

describe('QueryLocation with members', () => {
  afterEach(() => {
    select([]);
    onChange.mockClear();
  });

  it('selects and unselects a whole member, and keeps the others', () => {
    renderMembers([withGroups('rmp', ['FR', 'DE']), withGroups('crs', ['FR', 'DE'])]);
    expect(all('RMP')).toHaveAttribute('aria-checked', 'false');
    select(['crs:FR', 'rmp:FR']);
    expect(all('RMP')).toHaveAttribute('aria-checked', 'mixed');

    fireEvent.click(all('RMP'));
    let value = ['crs:FR', 'rmp:FR', 'rmp:DE'];
    expect(onChange).toHaveBeenLastCalledWith({ field: 'queryLocation', value });
    expect(selected()).toEqual(value);
    select(value);
    expect(all('RMP')).toHaveAttribute('aria-checked', 'true');

    fireEvent.click(all('RMP'));
    value = ['crs:FR'];
    expect(onChange).toHaveBeenLastCalledWith({ field: 'queryLocation', value });
    expect(selected()).toEqual(value);
  });

  it('selects and unselects the locations of all members', () => {
    renderMembers([withGroups('rmp', ['FR', 'DE']), withGroups('crs', ['FR', 'DE'])]);
    select(['crs:FR']);
    expect(all('All locations')).toHaveAttribute('aria-checked', 'mixed');
    fireEvent.click(all('All locations'));
    // In the order shown.
    const value = ['crs:FR', 'crs:DE', 'rmp:DE', 'rmp:FR'];
    expect(onChange).toHaveBeenLastCalledWith({ field: 'queryLocation', value });
    select(value);
    expect(all('All locations')).toHaveAttribute('aria-checked', 'true');
    expect(all('CRS')).toHaveAttribute('aria-checked', 'true');
    fireEvent.click(all('All locations'));
    expect(onChange).toHaveBeenLastCalledWith({ field: 'queryLocation', value: [] });
  });

  it('does not select the locations of an unavailable member', () => {
    const down = withGroups('rmp', ['FR', 'DE']);
    for (const { locations } of down.devices) {
      for (const location of locations) {
        Object.assign(location, { member: { ...location.member, available: false } });
      }
    }
    renderMembers([down, withGroups('crs', ['FR', 'DE'])]);
    expect(all('RMP')).toHaveAttribute('aria-disabled', 'true');
    fireEvent.click(all('RMP'));
    expect(onChange).not.toHaveBeenCalled();
  });

  it('shows one group of cards for each member', () => {
    renderMembers(['rmp', 'crs', 'ocp', 'data', 'oxa'].map(id => withGroups(id, ['FR', 'DE'])));
    const rmp = screen.getByRole('group', { name: 'RMP' });
    expect(within(rmp).getAllByRole('checkbox')).toHaveLength(3);
    expect(within(rmp).getByRole('checkbox', { name: 'rmp FR' })).toHaveAccessibleDescription('FR');
    expect(screen.getAllByRole('checkbox')).toHaveLength(16);
  });

  it('uses the select for many locations', () => {
    const groups = Array.from({ length: 49 }, (_, index) => `g${index}`);
    renderMembers([withGroups('rmp', groups)]);
    expect(screen.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(screen.getByRole('combobox')).toBeInTheDocument();
  });
});
