import { act, cleanup, fireEvent, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { directive, makeMember, membersFetch } from '~/__tests__/members';
import { IMPORT_WAIT, makeConfig, renderWithProviders } from '~/__tests__/render';
import { MembersProvider } from '~/context';
import { useHistoryView } from '~/hooks';
import { MemberLookup, referenceLocations } from './member-lookup';

import type { DeviceGroup, Member } from '~/types';

/** A member with two locations; only the second has the query type. */
function withTwo(id: string, reference: string | null, names = ['Ping', 'BGP Route']): Member {
  const member = makeMember(id, { reference });
  const [group] = member.devices as DeviceGroup[];
  const [location] = group.locations;
  const locations = names.map((name, index) => ({
    ...location,
    id: `${id}:${index}`,
    name: `${id} ${index}`,
    directives: [directive(`${id}_${index}`, name)],
  }));
  return { ...member, devices: [{ ...group, locations }] } as unknown as Member;
}

afterEach(() => {
  cleanup();
  act(() => void useHistoryView.getState().takeReuse());
  vi.unstubAllGlobals();
});

describe('referenceLocations', () => {
  it('takes one location of each member that can answer', () => {
    const both = ['BGP Route', 'BGP Route'];
    const members = [
      withTwo('chosen', 'chosen:1', both),
      withTwo('first', null, both),
      withTwo('unfit', 'unfit:0'),
      withTwo('none', null, ['Ping', 'Ping']),
      makeMember('down', { state: 'down' }),
    ];
    expect(referenceLocations({ members, events: [] }, 'BGP Route').map(l => l.id)).toEqual([
      'chosen:1',
      'first:0',
      'unfit:1',
    ]);
    expect(referenceLocations(undefined, 'BGP Route')).toEqual([]);
  });
});

describe('MemberLookup', () => {
  function renderLookup(lookup: string | null, members = [makeMember('rmp'), makeMember('crs')]) {
    vi.stubGlobal(
      'fetch',
      membersFetch(() => ({ members })),
    );
    return renderWithProviders(
      <MembersProvider>
        <MemberLookup />
        <p>ready</p>
      </MembersProvider>,
      { config: makeConfig({ members: { enable: true, keepalive: 30, lookup } }) },
    );
  }

  it('runs the query on every member', async () => {
    renderLookup('BGP Route');
    const input = await screen.findByLabelText('Which networks see this address?', {}, IMPORT_WAIT);
    const button = screen.getByRole('button', { name: 'Look up' });
    expect(button).toBeDisabled();
    fireEvent.change(input, { target: { value: ' 192.0.2.1 ' } });
    fireEvent.click(button);
    expect(useHistoryView.getState().takeReuse()).toEqual({
      mode: 'rerun',
      locations: ['RMP Paris', 'CRS Paris'],
      query: {
        queryLocation: ['rmp:paris', 'crs:paris'],
        queryType: 'BGP Route',
        queryTypeName: 'BGP Route',
        queryTarget: ['192.0.2.1'],
        queryVariables: {},
      },
    });
  });

  it('names the member that declares the address, and can query only it', async () => {
    renderLookup('BGP Route', [
      makeMember('rmp', { prefixes: ['192.0.2.0/24'] }),
      makeMember('crs'),
    ]);
    const input = await screen.findByLabelText('Which networks see this address?', {}, IMPORT_WAIT);
    fireEvent.change(input, { target: { value: '192.0.2.1' } });
    expect(screen.getByText('192.0.2.0/24 is declared by RMP')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: 'Query RMP only' }));
    expect(useHistoryView.getState().takeReuse()?.query.queryLocation).toEqual(['rmp:paris']);
    fireEvent.change(input, { target: { value: '198.51.100.1' } });
    expect(screen.queryByText(/is declared by/)).not.toBeInTheDocument();
  });

  it('is hidden without a query type', async () => {
    renderLookup(null);
    await screen.findByText('ready');
    expect(screen.queryByRole('search')).not.toBeInTheDocument();
  });
});
