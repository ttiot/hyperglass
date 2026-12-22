import { Badge, Box, Flex, Heading, Image, Link, Stack, Text } from '@chakra-ui/react';
import { useId, useState } from 'react';
import { useConfig } from '~/context';
import { DynamicIcon } from '~/elements';
import { useColorValue, useDayjsLocale } from '~/hooks';
import { formatAge } from '~/util';

import type { Member, MemberState } from '~/types';

const STATE_COLOR: Record<MemberState, string> = {
  up: 'green',
  maintenance: 'blue',
  degraded: 'orange',
  down: 'red',
};

/** The member's logo for the color mode, or its other one. Nothing if it has none. */
const MemberLogo = (props: { member: Member }): JSX.Element | null => {
  const { member } = props;
  const mode = useColorValue<'light' | 'dark', 'light' | 'dark'>('light', 'dark');
  const [failed, setFailed] = useState(false);
  const logo = member.logos.includes(mode) ? mode : member.logos[0];
  if (logo === undefined || failed) {
    return null;
  }
  return (
    <Image
      src={`/api/members/${member.id}/logo/${logo}`}
      // The member's name is next to it.
      alt=""
      maxH={10}
      maxW="50%"
      objectFit="contain"
      onError={() => setFailed(true)}
    />
  );
};

const Fact = (props: { label: string; children: React.ReactNode }): JSX.Element => (
  <Text fontSize="sm" overflowWrap="anywhere">
    <Text as="span" fontWeight="semibold">
      {props.label}
    </Text>{' '}
    {props.children}
  </Text>
);

/** One member of the portal: its state, what it says about itself and its locations. */
export const MemberCard = (props: { member: Member }): JSX.Element => {
  const { member } = props;
  const {
    web: { text, locale },
  } = useConfig();
  const dayjsLocale = useDayjsLocale(locale);
  const headingId = useId();
  const bg = useColorValue('white', 'blackSolid.600');
  const muted = useColorValue('gray.600', 'gray.400');
  const states: Record<MemberState, string> = {
    up: text.memberUp,
    maintenance: text.memberMaintenance,
    degraded: text.memberDegraded,
    down: text.memberDown,
  };
  const names = member.devices.flatMap(group => group.locations.map(location => location.name));
  const details = [member.organization, member.primaryAsn ? `AS${member.primaryAsn}` : '']
    .filter(Boolean)
    .join(' · ');

  return (
    <Stack
      as="article"
      aria-labelledby={headingId}
      bg={bg}
      p={5}
      gap={3}
      rounded="lg"
      borderWidth="1px"
      shadow="sm"
      textAlign="left"
    >
      <Flex justify="space-between" align="center" gap={3} minH={10}>
        <Heading as="h2" id={headingId} size="md" overflowWrap="anywhere">
          {member.name}
        </Heading>
        <MemberLogo member={member} />
      </Flex>
      <Box>
        <Badge colorPalette={STATE_COLOR[member.state]} textTransform="none">
          {states[member.state]}
        </Badge>
      </Box>
      {member.maintenance && <Text fontSize="sm">{member.maintenance}</Text>}
      {member.description && <Text fontSize="sm">{member.description}</Text>}
      {details && (
        <Text fontSize="sm" color={muted}>
          {details}
        </Text>
      )}
      <Fact label={`${text.membersLocations} (${member.locations})`}>{names.join(', ')}</Fact>
      <Fact label={text.membersVersion}>{member.version}</Fact>
      {member.state !== 'up' && (
        <Fact label={text.membersLastSeen}>
          {formatAge(member.lastSeen, locale, dayjsLocale).absolute}
        </Fact>
      )}
      <Link href={member.url} target="_blank" rel="noopener noreferrer" fontSize="sm" mt="auto">
        {text.membersVisit}
        <DynamicIcon icon={{ fi: 'FiExternalLink' }} boxSize="12px" aria-hidden="true" />
      </Link>
    </Stack>
  );
};
