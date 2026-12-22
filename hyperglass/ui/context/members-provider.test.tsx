import { act, screen, waitFor } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { makeMember, membersFetch } from '~/__tests__/members';
import { makeConfig, renderWithProviders, testConfig } from '~/__tests__/render';
import { useLGQuery } from '~/hooks';
import { useFormState } from '~/hooks/use-form-state';
import { useConfig } from './config';
import { MembersProvider, useMembersReady } from './members-provider';

import type { MemberList } from '~/types';

const portal = makeConfig({ members: { enable: true, keepalive: 30 } });

const Probe = (): JSX.Element => {
  const { devices } = useConfig();
  const ready = useMembersReady();
  const ids = devices.flatMap(group => group.locations.map(location => location.id));
  return <output>{ready ? ids.join(' ') : 'waiting'}</output>;
};

function renderProbe(config = portal) {
  return renderWithProviders(
    <MembersProvider>
      <Probe />
    </MembersProvider>,
    { config },
  );
}

const own = testConfig.devices.flatMap(group => group.locations.map(location => location.id));

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe('MembersProvider', () => {
  it('does nothing without members', () => {
    const fetchMock = vi.fn();
    vi.stubGlobal('fetch', fetchMock);
    renderProbe(testConfig);
    expect(screen.getByRole('status')).toHaveTextContent(own.join(' '));
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("adds the members' locations once they are known", async () => {
    vi.stubGlobal(
      'fetch',
      membersFetch(() => ({ members: [makeMember('rmp'), makeMember('crs')], events: [] })),
    );
    renderProbe();
    expect(screen.getByRole('status')).toHaveTextContent('waiting');
    await waitFor(() =>
      expect(screen.getByRole('status')).toHaveTextContent(
        [...own, 'rmp:paris', 'crs:paris'].join(' '),
      ),
    );
  });

  it("still offers the portal's own locations when the members can't be read", async () => {
    vi.stubGlobal('fetch', async () => new Response('', { status: 500 }));
    renderProbe();
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent(own.join(' ')), {
      timeout: 5000,
    });
  });

  it('shows a member that joins later', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let list: MemberList = { members: [], events: [] };
    vi.stubGlobal(
      'fetch',
      membersFetch(() => list),
    );
    renderProbe();
    await waitFor(() => expect(screen.getByRole('status')).not.toHaveTextContent('waiting'));
    list = { members: [makeMember('rmp')], events: [] };
    await act(() => vi.advanceTimersByTimeAsync(30_000));
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('rmp:paris'));
  });
});

describe('a query to a member', () => {
  const Query = (props: { location: string; type: string }): JSX.Element => {
    const { data } = useLGQuery({
      queryLocation: props.location,
      queryTarget: ['192.0.2.0/24'],
      queryType: props.type,
      queryVariables: {},
    });
    return <output>{(data?.output as string | undefined) ?? ''}</output>;
  };

  const Ready = (props: { location: string; type: string }): JSX.Element | null =>
    useMembersReady() ? <Query {...props} /> : null;

  function run(location: string, type: string, filtered = [] as unknown[]) {
    useFormState.setState({
      form: { ...useFormState.getState().form, queryType: type },
      filtered: { types: filtered, groups: [] } as never,
    });
    const requests: [string, unknown][] = [];
    vi.stubGlobal(
      'fetch',
      membersFetch(
        () => ({ members: [makeMember('rmp'), makeMember('crs')], events: [] }),
        (url, init) => {
          requests.push([url, init?.body ? JSON.parse(String(init.body)) : null]);
          return url.endsWith('/enrichment')
            ? { status: 'complete' }
            : { output: 'done', level: 'success', id: 'abc', enrichment: 'pending' };
        },
      ),
    );
    renderWithProviders(
      <MembersProvider>
        <Ready location={location} type={type} />
      </MembersProvider>,
      { config: portal },
    );
    return requests;
  }

  it("goes through the portal, under the member's own location id", async () => {
    const requests = run('rmp:paris', 'rmp_route');
    await waitFor(() => expect(screen.getByRole('status')).toHaveTextContent('done'));
    expect(requests[0]).toEqual([
      '/api/members/rmp/query',
      expect.objectContaining({ queryLocation: 'paris', queryType: 'rmp_route' }),
    ]);
    await waitFor(() => expect(requests[1]?.[0]).toBe('/api/members/rmp/query/abc/enrichment'));
  });

  it("sends each member its own directive of the query type's name", async () => {
    const [{ devices }] = [makeMember('rmp')];
    const requests = run('crs:paris', 'rmp_route', devices[0].locations[0].directives);
    await waitFor(() => expect(requests.length).toBeGreaterThan(0));
    expect(requests[0]).toEqual([
      '/api/members/crs/query',
      expect.objectContaining({ queryType: 'crs_route' }),
    ]);
  });

  it("leaves the portal's own locations on its own API", async () => {
    const requests = run('router_one', '__hyperglass_juniper_bgp_route__');
    await waitFor(() => expect(requests.length).toBeGreaterThan(0));
    expect(requests[0]).toEqual([
      '/api/query',
      expect.objectContaining({ queryLocation: 'router_one' }),
    ]);
  });
});
