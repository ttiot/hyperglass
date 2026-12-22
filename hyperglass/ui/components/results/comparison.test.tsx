import { act, cleanup, screen, within } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { makeMember, membersFetch } from '~/__tests__/members';
import { makeConfig, makeQueryClient, renderWithProviders } from '~/__tests__/render';
import { useFormState } from '~/hooks';
import { Comparison, differences, finding, usedRoute } from './comparison';

import type { DeviceGroup } from '~/types';

type Route = StructuredResponse['routes'][number];

function route(prefix: string, values: Partial<Route> = {}): Route {
  return {
    prefix,
    active: true,
    as_path: [64500, 64501],
    as_set_origin: false,
    next_hop: '192.0.2.9',
    source_as: 64501,
    rpki_state: 1,
    ...values,
  } as Route;
}

function answer(output: unknown, level = 'success'): QueryResponse {
  return { output, level, format: 'application/json' } as unknown as QueryResponse;
}

const table = (...routes: Route[]) =>
  answer({ vrf: 'default', count: routes.length, routes, winning_weight: 'high' });

describe('usedRoute', () => {
  it('is the most specific active route', () => {
    const routes = [
      route('10.0.0.0/8'),
      route('10.1.0.0/16'),
      route('10.1.1.0/24', { active: false }),
    ];
    expect(usedRoute(routes)?.prefix).toBe('10.1.0.0/16');
    // Some platforms mark no route as active.
    expect(usedRoute([routes[2]])?.prefix).toBe('10.1.1.0/24');
    expect(usedRoute([])).toBeNull();
  });
});

describe('finding', () => {
  it.each([
    [undefined, false, 'running'],
    [undefined, true, 'failed'],
    [table(route('2001:db8::/32')), false, 'route'],
    [table(route('::/0')), false, 'default'],
    [table(), false, 'none'],
    [answer('RMP is not available right now.', 'warning'), false, 'failed'],
    [answer('Refused', 'danger'), false, 'failed'],
    [answer('raw text'), false, 'other'],
  ])('reads response %#', (data, isError, verdict) => {
    expect(finding(data, isError).verdict).toBe(verdict);
  });
});

describe('differences', () => {
  it('names the fields that differ', () => {
    const one = route('192.0.2.0/24');
    expect(differences([one, one])).toEqual([]);
    expect(differences([one, route('192.0.0.0/16', { source_as: 1, rpki_state: 0 })])).toEqual([
      'prefix',
      'source_as',
      'rpki_state',
    ]);
    // The network that originates the route has no AS path to it.
    expect(differences([one, route('192.0.2.0/24', { as_path: [], source_as: 0 })])).toEqual([]);
  });
});

describe('Comparison', () => {
  const ids = ['rmp', 'crs', 'ocp'];
  const members = ids.map(id => makeMember(id));
  const devices = members.flatMap(member => member.devices as DeviceGroup[]);
  const initial = useFormState.getState();

  function show(responses: QueryResponse[], enable = true) {
    const form = {
      queryLocation: ids.map(id => `${id}:paris`),
      queryType: 'rmp_route',
      queryTarget: ['192.0.2.1'],
      queryVariables: {},
    };
    act(() => useFormState.setState({ form }));
    const queryClient = makeQueryClient();
    queryClient.setQueryData(['/api/members'], { members, events: [] });
    vi.stubGlobal(
      'fetch',
      membersFetch(() => ({ members })),
    );
    responses.forEach((response, index) => {
      const query = { ...form, queryLocation: form.queryLocation[index] };
      queryClient.setQueryData(['/api/query', query], response);
    });
    const config = makeConfig({ members: { enable, keepalive: 30, lookup: 'BGP Route' } });
    return renderWithProviders(<Comparison />, { config: { ...config, devices }, queryClient });
  }

  afterEach(() => {
    cleanup();
    act(() => useFormState.setState(initial, true));
    vi.unstubAllGlobals();
  });

  it('shows a line for each location, also one still querying', () => {
    show([table(route('192.0.2.0/24')), table(route('0.0.0.0/0'))]);
    expect(screen.getByRole('status')).toHaveTextContent('1 of 3 have a route');
    const line = (name: RegExp) => within(screen.getByRole('row', { name }));
    expect(line(/RMP Paris/).getByText('192.0.2.0/24')).toBeInTheDocument();
    expect(line(/RMP Paris/).getAllByText('64501')).toHaveLength(2);
    expect(line(/CRS Paris/).getByText('Default route only')).toBeInTheDocument();
    expect(line(/OCP Paris/).getByText('Querying')).toBeInTheDocument();
  });

  it('suggests a network once all answered, and warns of differences', () => {
    const far = table(route('192.0.2.0/24'));
    show([far, table(route('192.0.2.0/25'))]);
    expect(screen.queryByText(/Suggested network/)).not.toBeInTheDocument();
    cleanup();
    show([far, table(route('192.0.2.0/25')), table()]);
    expect(screen.getByText('Suggested network: CRS')).toBeInTheDocument();
    expect(screen.getByText('CRS has the most specific route, 192.0.2.0/25')).toBeInTheDocument();
    expect(screen.getByText('These locations disagree on: Prefix')).toBeInTheDocument();
  });

  it('shows why a location has no result', () => {
    show([
      table(route('192.0.2.0/24')),
      answer('CRS is not available right now.', 'warning'),
      table(),
    ]);
    const line = (name: RegExp) => within(screen.getByRole('row', { name }));
    expect(line(/CRS Paris/).getByText('No result')).toBeInTheDocument();
    expect(line(/CRS Paris/).getByText('CRS is not available right now.')).toBeInTheDocument();
    expect(line(/OCP Paris/).getByText('No route')).toBeInTheDocument();
  });

  it('is hidden without a table of routes, and without members', () => {
    show([answer('text'), answer('text')]);
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
    cleanup();
    show([table(route('192.0.2.0/24'))], false);
    expect(screen.queryByRole('table')).not.toBeInTheDocument();
  });
});
