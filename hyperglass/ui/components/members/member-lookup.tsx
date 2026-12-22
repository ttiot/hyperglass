import { Button, Field, Flex, Input, Text } from '@chakra-ui/react';
import { useState } from 'react';
import { useConfig, useMembers } from '~/context';
import { DynamicIcon } from '~/elements';
import { useHistoryView, useStrf } from '~/hooks';
import { declaredBy } from './suggestion';

import type { Device, DeviceGroup, Member, MemberList } from '~/types';

/** The locations of a member that can run a query type now. */
export function memberLocations(member: Member, queryType: string): Device[] {
  if (member.state !== 'up') {
    return [];
  }
  return (member.devices as DeviceGroup[])
    .flatMap(group => group.locations)
    .filter(location => location.directives.some(d => d.name === queryType));
}

/**
 * The location to ask in each member that can be queried: the one the member chose, or its
 * first with the query type.
 */
export function referenceLocations(list: MemberList | undefined, queryType: string): Device[] {
  return (list?.members ?? []).flatMap(member => {
    const locations = memberLocations(member, queryType);
    const chosen = locations.find(location => location.id === member.reference) ?? locations[0];
    return chosen === undefined ? [] : [chosen];
  });
}

/** Asks one location of every member for the route to an address. */
export const MemberLookup = (): JSX.Element | null => {
  const {
    members: { lookup },
    web: { text },
  } = useConfig();
  const { data } = useMembers();
  const strF = useStrf();
  const [target, setTarget] = useState('');
  const locations = lookup === null ? [] : referenceLocations(data, lookup);

  if (lookup === null || locations.length === 0) {
    return null;
  }

  // Known from what the members declare: no device is queried.
  const declared = declaredBy(data, target);
  const owner = declared?.members.length === 1 ? declared.members[0] : null;
  const owned = owner === null || lookup === null ? [] : memberLocations(owner, lookup);

  function run(locations: Device[]): void {
    const value = target.trim();
    if (value !== '' && lookup !== null) {
      // Through the form, for its checks and the resolution of a hostname.
      useHistoryView.getState().run(
        {
          queryLocation: locations.map(location => location.id),
          queryType: lookup,
          queryTypeName: lookup,
          queryTarget: [value],
          queryVariables: {},
        },
        locations.map(location => location.name),
      );
    }
  }

  function submit(event: React.FormEvent): void {
    event.preventDefault();
    run(locations);
  }

  return (
    <Flex as="form" role="search" onSubmit={submit} w="100%" maxW="xl" mx="auto" mb={6}>
      <Field.Root>
        <Field.Label fontWeight="bold">{text.lookupTitle}</Field.Label>
        <Flex w="100%" gap={2}>
          <Input
            size="lg"
            flex="1"
            value={target}
            fontFamily="mono"
            autoComplete="off"
            placeholder="192.0.2.1"
            onChange={event => setTarget(event.target.value)}
          />
          <Button type="submit" size="lg" colorPalette="primary" disabled={target.trim() === ''}>
            <DynamicIcon icon={{ fi: 'FiSearch' }} boxSize="18px" aria-hidden="true" />
            {text.lookupRun}
          </Button>
        </Flex>
        <Flex role="status" align="center" gap={3} wrap="wrap" minH={8} fontSize="sm">
          {declared && (
            <Text>
              {strF(text.suggestDeclared, {
                prefix: declared.prefix,
                member: declared.members.map(member => member.name).join(', '),
              })}
            </Text>
          )}
          {owner && owned.length > 0 && (
            <Button size="xs" variant="outline" type="button" onClick={() => run(owned)}>
              {strF(text.suggestRun, { member: owner.name })}
            </Button>
          )}
        </Flex>
      </Field.Root>
    </Flex>
  );
};
