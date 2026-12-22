import { Alert, Box, Button, Flex, Heading, SimpleGrid, Text } from '@chakra-ui/react';
import { useEffect, useRef } from 'react';
import { useConfig, useMembers } from '~/context';
import { DynamicIcon, Loading } from '~/elements';
import { useMembersView } from '~/hooks';
import { MemberCard } from './member-card';
import { MemberEvents } from './member-events';
import { MemberLatency } from './member-latency';

/** Leave the page as the browser's Back button does, so both stay in step. */
function leave(): void {
  if (window.history.state?.ultraglass === 'members') {
    window.history.back();
  } else {
    // Opened from its address: there is no form to go back to.
    window.history.replaceState(window.history.state, '', window.location.pathname);
    useMembersView.getState().close();
  }
}

/** A portal's page with a card for each member. */
export const MembersPage = (): JSX.Element => {
  const {
    web: { text },
  } = useConfig();
  const { data, isError, isPending } = useMembers();
  const heading = useRef<HTMLHeadingElement>(null);

  // The button that opened the page is gone: focus what replaced it.
  useEffect(() => {
    heading.current?.focus();
  }, []);

  return (
    <Box w="100%" maxW="7xl" mx="auto" my={4}>
      <Flex align="center" justify="space-between" mb={6} gap={4}>
        <Heading as="h1" size="xl" ref={heading} tabIndex={-1} _focus={{ outline: 'none' }}>
          {text.membersTitle}
        </Heading>
        <Button size="sm" variant="outline" colorPalette="secondary" onClick={leave}>
          <DynamicIcon icon={{ fi: 'FiArrowLeft' }} boxSize="16px" aria-hidden="true" />
          {text.membersBack}
        </Button>
      </Flex>
      {/* With the last list still shown, the states may be old: say so too. */}
      {isError && (
        <Alert.Root status="error" mb={4}>
          <Alert.Indicator />
          <Alert.Title>{text.membersError}</Alert.Title>
        </Alert.Root>
      )}
      {isPending && <Loading />}
      {data?.members.length === 0 && <Text>{text.membersEmpty}</Text>}
      <SimpleGrid columns={{ base: 1, md: 2, xl: 3 }} gap={6}>
        {data?.members.map(member => (
          <MemberCard key={member.id} member={member} />
        ))}
      </SimpleGrid>
      {data && <MemberLatency list={data} />}
      {data && <MemberEvents events={data.events} />}
    </Box>
  );
};
