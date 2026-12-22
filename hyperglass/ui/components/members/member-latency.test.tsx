import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { directive, makeMember } from '~/__tests__/members';
import { makeConfig, renderWithProviders } from '~/__tests__/render';
import { MemberEvents } from './member-events';
import { averageLatency, MemberLatency } from './member-latency';

import type { DeviceGroup, Member } from '~/types';

describe('averageLatency', () => {
  it.each([
    ['rtt min/avg/max/mdev = 1.1/2.25/3.3/0.1 ms', 2.25],
    ['round-trip min/avg/max/stddev = 0.4/0.5/0.6/0.1 ms', 0.5],
    ['Success rate is 100 percent (5/5), round-trip min/avg/max = 1/4/8 ms', 4],
    ['    round-trip min/avg/max = 10/20/30 ms', 20],
    ['sent=5 received=5 packet-loss=0% min-rtt=1ms avg-rtt=2ms max-rtt=3ms', 2],
    ['sent=5 received=5 min-rtt=1ms10us avg-rtt=1ms250us max-rtt=2ms', 1.25],
    ['5 packets transmitted, 0 received, 100% packet loss', null],
  ])('reads %j', (output, expected) => {
    expect(averageLatency(output)).toBe(expected);
  });
});

function withPing(id: string, probe: string | null): Member {
  const member = makeMember(id, { probe });
  const [group] = member.devices as DeviceGroup[];
  const locations = [{ ...group.locations[0], directives: [directive(`${id}_ping`, 'Ping')] }];
  return { ...member, devices: [{ ...group, locations }] } as unknown as Member;
}

describe('MemberLatency', () => {
  const config = makeConfig({ members: { enable: true, latency: 'Ping' } });

  afterEach(() => {
    cleanup();
    vi.unstubAllGlobals();
  });

  it('pings from each member to the others', async () => {
    const fetch = vi.fn(async (url: string, init: RequestInit) => {
      const ok = url.includes('rmp');
      const output = ok ? 'rtt min/avg/max/mdev = 1/2/3/0 ms' : 'timeout';
      return new Response(JSON.stringify({ output, body: init.body }), { status: ok ? 200 : 504 });
    });
    vi.stubGlobal('fetch', fetch);
    const members = [
      withPing('rmp', '10.0.0.1'),
      withPing('crs', '10.0.0.2'),
      withPing('ocp', null),
    ];
    renderWithProviders(<MemberLatency list={{ members, events: [] }} />, { config });
    expect(fetch).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole('button', { name: 'Measure' }));
    const line = (name: string) =>
      within(screen.getByRole('row', { name: new RegExp(`^${name}`) }));
    await waitFor(() => expect(line('RMP').getByText('2.0 ms')).toBeInTheDocument());
    await waitFor(() => expect(line('OCP').getAllByText('No result')).toHaveLength(2));
    // RMP to CRS, CRS to RMP, and OCP, without an address of its own, to both.
    expect(fetch).toHaveBeenCalledTimes(4);
    const [url, init] = fetch.mock.calls.find(call => call[0].includes('rmp')) ?? [];
    expect(url).toBe('/api/members/rmp/query');
    expect(JSON.parse(String(init?.body))).toEqual({
      queryLocation: 'paris',
      queryTarget: ['10.0.0.2'],
      queryType: 'rmp_ping',
      queryVariables: {},
    });
  });

  it('is hidden without an address to ping', () => {
    const members = [withPing('rmp', '10.0.0.1'), makeMember('crs')];
    renderWithProviders(<MemberLatency list={{ members, events: [] }} />, { config });
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });
});

describe('MemberEvents', () => {
  it('lists the events', () => {
    const events = [
      { id: 2, name: 'RMP', kind: 'down' as const, age: 60 },
      { id: 1, name: 'RMP', kind: 'registered' as const, age: 600 },
    ];
    renderWithProviders(<MemberEvents events={events} />);
    const rows = screen.getAllByRole('row');
    expect(rows[0]).toHaveTextContent(/RMP.*Down/);
    expect(rows[1]).toHaveTextContent(/RMP.*Registered/);
  });
});
