import { Box, Flex, Stack, Wrap, WrapItem, chakra, useFieldContext } from '@chakra-ui/react';
import { useId, useMemo } from 'react';
import { useFormContext } from 'react-hook-form';
import { useShallow } from 'zustand/react/shallow';
import { LocationCard, LocationRow, Select } from '~/components';
import { isMultiValue, isSingleValue } from '~/components/select';
import { useConfig } from '~/context';
import { useColorValue, useFormState } from '~/hooks';

import type { SelectOnChange } from '~/components/select';
import type { DeviceGroup, FormData, OnChangeArgs, OptionGroup, SingleOption } from '~/types';

/** Location option type alias for future extensions. */
export type LocationOption = SingleOption;

interface QueryLocationProps {
  onChange: (f: OnChangeArgs) => void;
  label: string;
}

function buildOptions(devices: DeviceGroup[], unavailable: string): OptionGroup<LocationOption>[] {
  return devices
    .map(group => {
      const label = group.group;
      const options = group.locations
        .map(
          loc =>
            ({
              label: loc.name,
              value: loc.id,
              group: loc.group,
              ...(loc.member && !loc.member.available
                ? { isDisabled: true, tags: [unavailable] }
                : {}),
              data: {
                avatar: loc.avatar,
                description: loc.description,
              },
            }) as SingleOption,
        )
        .sort((a, b) => (a.label < b.label ? -1 : a.label > b.label ? 1 : 0));
      return { label: label ?? '', options };
    })
    .sort((a, b) =>
      (a.label ?? 0) < (b.label ?? 0) ? -1 : (a.label ?? 0) > (b.label ?? 0) ? 1 : 0,
    );
}

/** The most panels on a line. */
const MAX_PANELS = 6;

/** With members, `auto` shows cards for up to this many locations. */
const MAX_MEMBER_CARDS = 48;

/**
 * The groups to show as cards: the locations of a portal's member are one group, however
 * many groups the member has. The name of the member's own group goes on the card.
 */
function cardGroups(devices: DeviceGroup[]): DeviceGroup[] {
  const groups = new Map<string, DeviceGroup>();
  for (const group of devices) {
    for (const location of group.locations) {
      const { member } = location;
      const label = member ? member.name : (group.group ?? '');
      const key = member ? `member:${member.id}` : `group:${label}`;
      const own = member ? (group.group ?? '').slice(`${member.name} / `.length) : '';
      const description = [own, location.description].filter(Boolean).join(' · ') || null;
      const shown = groups.get(key) ?? { ...group, group: label, locations: [] };
      shown.locations.push({ ...location, description });
      groups.set(key, shown);
    }
  }
  return [...groups.values()];
}

export const QueryLocation = (props: QueryLocationProps): JSX.Element => {
  const { onChange, label } = props;

  const {
    devices,
    web: { locationDisplayMode, text },
  } = useConfig();
  const {
    formState: { errors },
  } = useFormContext<FormData>();
  const selections = useFormState(s => s.selections);
  const setSelection = useFormState(s => s.setSelection);
  const { form, filtered } = useFormState(useShallow(({ form, filtered }) => ({ form, filtered })));
  const options = useMemo(() => buildOptions(devices, text.memberUnavailable), [devices, text]);
  const cardOptions = useMemo(
    () => buildOptions(cardGroups(devices), text.memberUnavailable),
    [devices, text],
  );
  const groupId = useId();
  const panelBg = useColorValue('white', 'blackSolid.600');
  // The form field around the cards: its visible label names their group, and its error
  // message describes it.
  const field = useFieldContext();

  const element = useMemo(() => {
    if (locationDisplayMode === 'dropdown') {
      return 'select';
    }
    if (locationDisplayMode === 'gallery') {
      return 'cards';
    }
    const locations = devices.flatMap(group => group.locations);
    if (locations.some(location => location.member)) {
      return locations.length <= MAX_MEMBER_CARDS ? 'cards' : 'select';
    }
    const groups = options.length;
    const maxOptionsPerGroup = Math.max(0, ...options.map(opt => opt.options.length));
    const showCards = groups < 5 && maxOptionsPerGroup < 9;
    return showCards ? 'cards' : 'select';
  }, [options, devices, locationDisplayMode]);

  const noOverlap = useMemo(
    () => form.queryLocation.length > 1 && filtered.types.length === 0,
    [form, filtered],
  );

  /**
   * Update form and state when a card selections change.
   *
   * @param action Add or remove the option.
   * @param option Full option object.
   */
  function handleCardChange(action: 'add' | 'remove', option: SingleOption) {
    // The cards show `form.queryLocation`, so decide from it too.
    const exists = form.queryLocation.includes(option.value);
    if (action === 'add' && !exists) {
      const toAdd = [...form.queryLocation, option.value];
      const newSelections = [
        ...selections.queryLocation.filter(v => v.value !== option.value),
        option,
      ];
      setSelection('queryLocation', newSelections);
      onChange({ field: 'queryLocation', value: toAdd });
    } else if (action === 'remove' && exists) {
      const toRemove = form.queryLocation.filter(v => v !== option.value);
      setSelection(
        'queryLocation',
        selections.queryLocation.filter(v => v.value !== option.value),
      );
      onChange({ field: 'queryLocation', value: toRemove });
    }
  }

  /** Select or unselect all the locations of a group. */
  function handleGroupChange(action: 'add' | 'remove', group: OptionGroup<LocationOption>) {
    const ids = new Set(group.options.map(option => option.value));
    // One update for the whole group. Unavailable locations can't be selected.
    const added =
      action === 'add'
        ? group.options.filter(o => !o.isDisabled && !form.queryLocation.includes(o.value))
        : [];
    const addedIds = added.map(option => option.value);
    const isKept = (id: string) => (action === 'add' ? !addedIds.includes(id) : !ids.has(id));
    setSelection('queryLocation', [
      ...selections.queryLocation.filter(option => isKept(option.value)),
      ...added,
    ]);
    onChange({
      field: 'queryLocation',
      value: [...form.queryLocation.filter(isKept), ...addedIds],
    });
  }

  /**
   * Update form and state when select element values change.
   *
   * @param options Final value. React-select determines if an option is being added or removed and
   * only sends back the final value.
   */
  const handleSelectChange: SelectOnChange<LocationOption> = (options): void => {
    if (isMultiValue(options)) {
      onChange({ field: 'queryLocation', value: options.map(o => o.value) });
      setSelection<LocationOption>('queryLocation', options);
    } else if (isSingleValue(options)) {
      onChange({ field: 'queryLocation', value: options.value });
      setSelection<LocationOption>('queryLocation', [options]);
    }
  };

  if (element === 'cards') {
    const cards = (group: OptionGroup<LocationOption>) =>
      group.options.map(opt => (
        <LocationCard
          key={opt.value}
          option={opt}
          onChange={handleCardChange}
          hasError={noOverlap}
          isChecked={form.queryLocation.includes(opt.value)}
        />
      ));
    const rows = (group: OptionGroup<LocationOption>) =>
      group.options.map(opt => (
        <LocationRow
          key={opt.value}
          option={opt}
          onChange={handleCardChange}
          hasError={noOverlap}
          isChecked={form.queryLocation.includes(opt.value)}
        />
      ));
    const heading = (group: OptionGroup<LocationOption>, id: string, isHeading = true) => {
      if (group.options.length === 1) {
        return (
          <chakra.div id={id} px={3} py={2} fontSize="lg" fontWeight="bold">
            {group.label}
          </chakra.div>
        );
      }
      const isSelected = (option: LocationOption) => form.queryLocation.includes(option.value);
      const available = group.options.filter(option => !option.isDisabled);
      const isAny = group.options.some(isSelected);
      const isAll = isAny && available.every(isSelected);
      return (
        <LocationRow
          isHeading={isHeading}
          labelId={id}
          option={{ value: id, label: group.label ?? '', isDisabled: available.length === 0 }}
          isChecked={isAll}
          isPartial={isAny && !isAll}
          hasError={noOverlap}
          onChange={action => handleGroupChange(action, group)}
        />
      );
    };
    const everything = {
      label: text.allLocations,
      options: cardOptions.flatMap(group => group.options),
    };
    // All the panels fit on one line, unless that makes them too narrow to read.
    const columns = Math.min(cardOptions.length, MAX_PANELS);
    const panelWidth = `max(11rem, calc((100% - ${columns - 1}rem) / ${columns}))`;
    // The cards are checkboxes: group them under the field's label (or `label` outside a
    // form field), invalid and described by the field's error message while it has one,
    // and each named location group under its heading.
    const isInvalid = 'queryLocation' in errors;
    const groupProps = {
      role: 'group',
      'aria-labelledby': field?.ids.label,
      'aria-label': field ? undefined : label,
      'aria-invalid': isInvalid || undefined,
      'aria-describedby': isInvalid && field?.invalid ? field.ids.errorText : undefined,
    };
    return cardOptions.length === 1 ? (
      <Box {...groupProps}>
        {/* A list, as Chakra UI v2's `Wrap` rendered it. */}
        <Wrap
          as="ul"
          p={{ lg: 4 }}
          align="flex-start"
          listStyleType="none"
          gap={{ base: 4, lg: 8 }}
          justify={{ base: 'center', lg: 'center' }}
        >
          {cards(cardOptions[0]).map(card => (
            <WrapItem as="li" key={card.key}>
              {card}
            </WrapItem>
          ))}
        </Wrap>
      </Box>
    ) : (
      // A panel for each group, side by side and centered, also on an incomplete last row.
      <Stack w="100%" gap={3} {...groupProps}>
        <Box w="fit-content" mx="auto">
          {heading(everything, `${groupId}-all`, false)}
        </Box>
        <Flex w="100%" wrap="wrap" justify="center" align="stretch" gap={4}>
          {cardOptions.map((group, index) => (
            <Stack
              key={group.label}
              gap={1}
              p={3}
              w={{ base: '100%', sm: panelWidth }}
              maxW={{ sm: '18rem' }}
              bg={panelBg}
              rounded="lg"
              borderWidth="1px"
              shadow="sm"
              // Locations without a group: no heading, and no group without a name.
              {...(group.label ? { role: 'group', 'aria-labelledby': `${groupId}-${index}` } : {})}
            >
              {group.label && (
                <chakra.h3 borderBottomWidth="1px" pb={1}>
                  {heading(group, `${groupId}-${index}`)}
                </chakra.h3>
              )}
              {rows(group)}
            </Stack>
          ))}
        </Flex>
      </Stack>
    );
  }
  if (element === 'select') {
    return (
      <Select<LocationOption, true>
        isMulti
        options={options}
        aria-label={label}
        name="queryLocation"
        closeMenuOnSelect={true}
        onChange={handleSelectChange}
        value={selections.queryLocation}
        isError={typeof errors.queryLocation !== 'undefined'}
      />
    );
  }
  return <Flex>No Locations</Flex>;
};
