import { contains, parsePrefix } from '~/util/ip';

import type { Member, MemberList } from '~/types';

type Route = StructuredResponse['routes'][number];

export interface Declared {
  prefix: string;
  members: Member[];
}

export type Reason = 'declared' | 'origin' | 'only' | 'specific' | 'path';

export interface Suggestion {
  /** The member's ID, or the location's for a device of the portal itself. */
  owner: string;
  reason: Reason;
  prefix: string;
}

/** What a location found, for the ranking. */
export interface Candidate {
  owner: string;
  /** The AS number of the location's network. */
  asn: string;
  route: Route;
}

/** The members that declare the most specific prefix the target is in. */
export function declaredBy(list: MemberList | undefined, target: string): Declared | null {
  const wanted = parsePrefix(target);
  if (wanted === null) {
    return null;
  }
  let length = -1;
  let found: Declared | null = null;
  for (const member of list?.members ?? []) {
    for (const prefix of member.prefixes) {
      const declared = parsePrefix(prefix);
      if (declared === null || declared.length < length || !contains(declared, wanted)) {
        continue;
      }
      if (declared.length > length) {
        length = declared.length;
        found = { prefix, members: [] };
      }
      if (found !== null && !found.members.includes(member)) {
        found.members.push(member);
      }
    }
  }
  return found;
}

export function prefixLength(route: Route): number {
  return Number(route.prefix.split('/')[1] ?? 0);
}

function originates({ route, asn }: Candidate): boolean {
  return route.as_path.length === 0 || (asn !== '' && String(route.source_as) === asn);
}

/**
 * The network the target most likely belongs to: the one that declares it, else the one
 * that originates the route, has the most specific one, or the shortest AS path. `null`
 * when two are as likely.
 */
export function suggest(declared: Declared | null, candidates: Candidate[]): Suggestion | null {
  if (declared?.members.length === 1) {
    return { owner: declared.members[0].id, reason: 'declared', prefix: declared.prefix };
  }
  let left = candidates;
  const owners = (): number => new Set(left.map(candidate => candidate.owner)).size;
  const chosen = (reason: Reason): Suggestion => ({
    owner: left[0].owner,
    reason,
    prefix: left[0].route.prefix,
  });

  if (left.length === 0) {
    return null;
  }
  if (owners() === 1) {
    return chosen('only');
  }
  if (left.some(originates)) {
    left = left.filter(originates);
    if (owners() === 1) {
      return chosen('origin');
    }
  }
  const longest = Math.max(...left.map(({ route }) => prefixLength(route)));
  left = left.filter(({ route }) => prefixLength(route) === longest);
  if (owners() === 1) {
    return chosen('specific');
  }
  const shortest = Math.min(...left.map(({ route }) => route.as_path.length));
  left = left.filter(({ route }) => route.as_path.length === shortest);
  return owners() === 1 ? chosen('path') : null;
}
