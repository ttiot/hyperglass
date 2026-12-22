import { Button, Flex } from '@chakra-ui/react';
import { useConfig, useMembers } from '~/context';
import { DynamicIcon } from '~/elements';
import { useMembersView, useStrf } from '~/hooks';

/** Opens the page with the portal's members, and says how many can be queried. */
export const MembersButton = (): JSX.Element => {
  const { web } = useConfig();
  const strF = useStrf();
  const { data } = useMembers();
  const members = data?.members ?? [];
  const label = strF(web.text.membersOpen, {
    title: web.text.membersTitle,
    available: members.filter(m => m.state === 'up').length,
    total: members.length,
  });
  return (
    <Flex w="100%" justify="center" my={4}>
      <Button
        size="sm"
        variant="ghost"
        colorPalette="secondary"
        onClick={() => useMembersView.getState().open()}
      >
        <DynamicIcon icon={{ fi: 'FiGrid' }} boxSize="16px" aria-hidden="true" />
        {data === undefined ? web.text.membersTitle : label}
      </Button>
    </Flex>
  );
};
