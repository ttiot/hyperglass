import { Button, Field, Flex, Input } from '@chakra-ui/react';
import { useState } from 'react';
import { useConfig, useMembers } from '~/context';
import { DynamicIcon } from '~/elements';
import { useHistoryView } from '~/hooks';

import type { Device, DeviceGroup, MemberList } from '~/types';

/**
 * The location to ask in each member that can be queried: the one the member chose, or its
 * first with the query type.
 */
export function referenceLocations(list: MemberList | undefined, queryType: string): Device[] {
  return (list?.members ?? []).flatMap(member => {
    if (member.state !== 'up') {
      return [];
    }
    const locations = (member.devices as DeviceGroup[])
      .flatMap(group => group.locations)
      .filter(location => location.directives.some(d => d.name === queryType));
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
  const [target, setTarget] = useState('');
  const locations = lookup === null ? [] : referenceLocations(data, lookup);

  if (lookup === null || locations.length === 0) {
    return null;
  }

  function submit(event: React.FormEvent): void {
    event.preventDefault();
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
      </Field.Root>
    </Flex>
  );
};
