import { Avatar, Box, Flex, chakra } from '@chakra-ui/react';
import { useId } from 'react';
import { DynamicIcon } from '~/elements';
import { useColorValue } from '~/hooks';

import type { SingleOption } from '~/types';

interface LocationRowProps {
  option: SingleOption;
  isChecked: boolean;
  hasError: boolean;
  /** For a whole group: some of its locations are selected, not all. */
  isPartial?: boolean;
  /** The heading of a panel, which selects the whole group. */
  isHeading?: boolean;
  /** ID of the label, for the group it names. */
  labelId?: string;
  onChange(action: 'add' | 'remove', option: SingleOption): void;
}

/** A location in the panel of its group: a checkbox that takes one line. */
export const LocationRow = (props: LocationRowProps): JSX.Element => {
  const { option, isChecked, hasError, onChange, isPartial = false, isHeading = false } = props;
  const id = useId();
  const labelId = props.labelId ?? `${id}-label`;
  const isFilled = isChecked || isPartial;
  // A selected location that became unavailable can still be unselected.
  const isDisabled = option.isDisabled === true && !isFilled;
  const avatar = option.data?.avatar as string | null | undefined;
  const description = [...(option.isDisabled ? (option.tags ?? []) : []), option.data?.description]
    .filter(Boolean)
    .join(' · ');

  const accent = useColorValue('blue.500', 'blue.300');
  const error = useColorValue('red.500', 'red.300');
  const selectedBg = useColorValue('blue.50', 'whiteAlpha.200');
  const hoverBg = useColorValue('blackAlpha.50', 'whiteAlpha.100');
  const boxBorder = useColorValue('gray.400', 'whiteAlpha.500');
  const tick = useColorValue('white', 'black');
  const color = hasError ? error : accent;

  function toggle(): void {
    if (!isDisabled) {
      onChange(isChecked ? 'remove' : 'add', option);
    }
  }

  return (
    <Flex
      role="checkbox"
      tabIndex={0}
      aria-checked={isPartial ? 'mixed' : isChecked}
      aria-disabled={isDisabled || undefined}
      aria-labelledby={labelId}
      aria-describedby={description ? `${id}-description` : undefined}
      align="center"
      gap={3}
      px={3}
      py={2}
      rounded="md"
      cursor={isDisabled ? 'not-allowed' : 'pointer'}
      opacity={option.isDisabled ? 0.5 : undefined}
      bg={isChecked && !isHeading ? selectedBg : undefined}
      _hover={isDisabled || (isChecked && !isHeading) ? undefined : { bg: hoverBg }}
      _focusVisible={{
        outline: '2px solid transparent',
        outlineOffset: '2px',
        boxShadow: 'outline',
      }}
      onClick={toggle}
      onKeyDown={event => {
        // As a checkbox does. Space would scroll the page, and a held key repeats.
        if (event.key === ' ' || event.key === 'Enter') {
          event.preventDefault();
          if (!event.repeat) {
            toggle();
          }
        }
      }}
    >
      <Flex
        boxSize={5}
        flexShrink={0}
        align="center"
        justify="center"
        rounded="sm"
        borderWidth="2px"
        borderColor={isFilled ? color : boxBorder}
        bg={isFilled ? color : undefined}
        color={tick}
      >
        {isFilled && (
          <DynamicIcon
            icon={{ fi: isPartial ? 'FiMinus' : 'FiCheck' }}
            boxSize="14px"
            aria-hidden="true"
          />
        )}
      </Flex>
      <Box flex="1" minW={0} textAlign="left">
        <chakra.div
          id={labelId}
          fontSize={isHeading ? 'lg' : undefined}
          fontWeight={isHeading ? 'bold' : 'semibold'}
          overflowWrap="anywhere"
        >
          {option.label}
        </chakra.div>
        {description && (
          <chakra.div id={`${id}-description`} fontSize="xs" opacity={0.7}>
            {description}
          </chakra.div>
        )}
      </Box>
      {avatar && (
        <Avatar.Root boxSize={7} flexShrink={0}>
          <Avatar.Image src={avatar} alt="" />
        </Avatar.Root>
      )}
    </Flex>
  );
};
