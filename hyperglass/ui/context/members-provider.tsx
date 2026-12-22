import { useQuery } from '@tanstack/react-query';
import { createContext, useContext, useMemo } from 'react';
import { fetchWithTimeout } from '~/util';
import { HyperglassContext, useConfig } from './config';

import type { UseQueryResult } from '@tanstack/react-query';
import type { DeviceGroup, MemberList } from '~/types';

/** Whether the members' locations are known, or can't be: the form can then be shown. */
const MembersReadyContext = createContext<boolean>(true);

async function fetchMembers(): Promise<MemberList> {
  const response = await fetchWithTimeout('/api/members', { cache: 'no-store' }, 10_000);
  if (!response.ok) {
    throw new Error(response.statusText);
  }
  return await response.json();
}

function locationGroups(list: MemberList): DeviceGroup[] {
  return list.members.flatMap(member => member.devices as DeviceGroup[]);
}

function useMembersQuery<T>(select: (list: MemberList) => T): UseQueryResult<T> {
  const { members } = useConfig();
  return useQuery({
    queryKey: ['/api/members'],
    queryFn: fetchMembers,
    enabled: members.enable,
    select,
    retry: 1,
    // A member comes and goes at the pace of its signs of life.
    refetchInterval: Math.min(Math.max(members.keepalive, 10), 60) * 1000,
  });
}

const everything = (list: MemberList): MemberList => list;

/** The members of this portal, read again at an interval. */
export function useMembers(): UseQueryResult<MemberList> {
  return useMembersQuery(everything);
}

/** Whether the form can be shown: on a portal, once the members have been read. */
export const useMembersReady = (): boolean => useContext(MembersReadyContext);

/** Adds the members' locations to the configuration. React Query keeps the same objects
 * while nothing changed, so an unchanged list renders nothing again. */
const MembersLoader = (props: { children: React.ReactNode }): JSX.Element => {
  const config = useConfig();
  const { data: groups, isPending } = useMembersQuery(locationGroups);
  const value = useMemo(
    () => (groups === undefined ? config : { ...config, devices: [...config.devices, ...groups] }),
    [config, groups],
  );
  return (
    <MembersReadyContext.Provider value={!isPending}>
      <HyperglassContext.Provider value={value}>{props.children}</HyperglassContext.Provider>
    </MembersReadyContext.Provider>
  );
};

/**
 * On a portal, adds the locations of its members to the ones of the configuration.
 * Without members, does nothing.
 */
export const MembersProvider = (props: { children: React.ReactNode }): JSX.Element => {
  const { members } = useConfig();
  return members.enable ? <MembersLoader>{props.children}</MembersLoader> : <>{props.children}</>;
};
