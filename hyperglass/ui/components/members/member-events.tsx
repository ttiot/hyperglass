import { Badge, Box, Heading, Table } from '@chakra-ui/react';
import { useConfig } from '~/context';
import { useDayjsLocale } from '~/hooks';
import { formatAge } from '~/util';

import type { MemberList } from '~/types';

type Kind = MemberList['events'][number]['kind'];

const COLORS: Record<Kind, string> = {
  registered: 'green',
  down: 'red',
  back: 'green',
  removed: 'gray',
  unreachable: 'orange',
  reachable: 'green',
  maintenance: 'blue',
  maintenance_ended: 'green',
};

/** The members' latest arrivals, outages, returns and removals. */
export const MemberEvents = (props: { events: MemberList['events'] }): JSX.Element | null => {
  const {
    web: { text, locale },
  } = useConfig();
  const dayjsLocale = useDayjsLocale(locale);
  if (props.events.length === 0) {
    return null;
  }
  const labels: Record<Kind, string> = {
    registered: text.eventRegistered,
    down: text.eventDown,
    back: text.eventBack,
    removed: text.eventRemoved,
    unreachable: text.eventUnreachable,
    reachable: text.eventReachable,
    maintenance: text.eventMaintenance,
    maintenance_ended: text.eventMaintenanceEnded,
  };
  return (
    <Box as="section" aria-label={text.eventsTitle} mt={10} textAlign="left">
      <Heading as="h2" size="md" mb={3}>
        {text.eventsTitle}
      </Heading>
      <Table.ScrollArea borderWidth="1px" rounded="lg" maxH="md">
        <Table.Root size="sm">
          <Table.Body>
            {props.events.map(event => (
              <Table.Row key={event.id}>
                <Table.Cell whiteSpace="nowrap">
                  {formatAge(event.age, locale, dayjsLocale).absolute}
                </Table.Cell>
                <Table.Cell fontWeight="semibold">{event.name}</Table.Cell>
                <Table.Cell>
                  <Badge colorPalette={COLORS[event.kind]}>{labels[event.kind]}</Badge>
                </Table.Cell>
              </Table.Row>
            ))}
          </Table.Body>
        </Table.Root>
      </Table.ScrollArea>
    </Box>
  );
};
