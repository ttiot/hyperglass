import type { Device, Member, MemberList } from '~/types';

/** A directive as a member describes it. */
export function directive(id: string, name: string): Device['directives'][number] {
  return {
    id,
    name,
    fieldType: 'text',
    groups: [],
    description: 'Prefix',
    info: null,
    options: null,
    variables: [],
    multiple: false,
    retain: true,
  } as unknown as Device['directives'][number];
}

/** A member with one location, as `/api/members` describes it. */
export function makeMember(id: string, overrides: Partial<Member> = {}): Member {
  const name = id.toUpperCase();
  const state = overrides.state ?? 'up';
  return {
    id,
    name,
    description: '',
    organization: `Socle ${name}`,
    primaryAsn: '65000',
    url: `http://${id}.example/`,
    version: '3.0.0',
    state,
    maintenance: null,
    lastSeen: 5,
    locations: 1,
    logos: [],
    prefixes: [],
    probe: null,
    devices: [
      {
        group: name,
        locations: [
          {
            id: `${id}:paris`,
            name: `${name} Paris`,
            group: name,
            avatar: null,
            description: null,
            directives: [directive(`${id}_route`, 'BGP Route')],
            member: { id, name, available: state === 'up' },
          },
        ],
      },
    ],
    ...overrides,
  } as unknown as Member;
}

/** A `fetch` that answers `/api/members`, and other requests with `other`. */
export function membersFetch(
  list: () => Pick<MemberList, 'members'> & Partial<MemberList>,
  other: (url: string, init?: RequestInit) => unknown = () => ({}),
) {
  return async (input: RequestInfo | URL, init?: RequestInit): Promise<Response> => {
    const url = String(input);
    const body = url === '/api/members' ? { events: [], ...list() } : other(url, init);
    return new Response(JSON.stringify(body), {
      headers: { 'content-type': 'application/json' },
    });
  };
}
