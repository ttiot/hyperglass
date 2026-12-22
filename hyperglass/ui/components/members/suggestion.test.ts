import { describe, expect, it } from 'vitest';
import { makeMember } from '~/__tests__/members';
import { declaredBy, suggest } from './suggestion';

import type { Candidate } from './suggestion';

function candidate(owner: string, prefix: string, as_path: number[], asn = ''): Candidate {
  const route = { prefix, as_path, source_as: as_path.at(-1) ?? 0 } as Candidate['route'];
  return { owner, asn, route };
}

describe('declaredBy', () => {
  const list = {
    events: [],
    members: [
      makeMember('rmp', { prefixes: ['10.0.0.0/8', '2001:db8::/32'] }),
      makeMember('crs', { prefixes: ['10.1.0.0/16'] }),
      makeMember('ocp', { prefixes: ['10.0.0.0/8'] }),
    ],
  };

  it.each([
    ['10.1.2.3', '10.1.0.0/16', ['crs']],
    ['10.2.0.0/24', '10.0.0.0/8', ['rmp', 'ocp']],
    ['2001:db8::1', '2001:db8::/32', ['rmp']],
  ])('finds the most specific prefix of %s', (target, prefix, ids) => {
    const declared = declaredBy(list, target);
    expect(declared?.prefix).toBe(prefix);
    expect(declared?.members.map(member => member.id)).toEqual(ids);
  });

  it.each(['192.0.2.1', 'host.example', ''])('finds nothing for %j', target => {
    expect(declaredBy(list, target)).toBeNull();
  });
});

describe('suggest', () => {
  const far = candidate('rmp', '10.0.0.0/8', [1, 2, 3]);

  it('trusts what a member declares first', () => {
    const declared = { prefix: '10.0.0.0/8', members: [makeMember('ocp')] };
    expect(suggest(declared, [far])).toMatchObject({ owner: 'ocp', reason: 'declared' });
    const both = { prefix: '10.0.0.0/8', members: [makeMember('ocp'), makeMember('crs')] };
    expect(suggest(both, [far])).toMatchObject({ owner: 'rmp', reason: 'only' });
  });

  it.each([
    ['origin', candidate('crs', '10.0.0.0/8', [])],
    ['origin', candidate('crs', '10.0.0.0/8', [7, 8, 9, 64500], '64500')],
    ['specific', candidate('crs', '10.1.0.0/16', [1, 2, 3, 4])],
    ['path', candidate('crs', '10.0.0.0/8', [1, 3])],
  ])('ranks by %s', (reason, best) => {
    expect(suggest(null, [far, best])).toMatchObject({ owner: 'crs', reason });
  });

  it('says nothing when two are as likely, or none has a route', () => {
    expect(suggest(null, [far, { ...far, owner: 'crs' }])).toBeNull();
    expect(suggest(null, [])).toBeNull();
  });
});
