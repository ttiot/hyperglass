import { Alert, Badge, Box, Flex, Heading, Spinner, Table, Text } from '@chakra-ui/react';
import { skipToken, useQueries } from '@tanstack/react-query';
import { ASPath, MonoField, NextHop, OriginAS, RPKIState } from '~/components/output/fields';
import { declaredBy, prefixLength, suggest } from '~/components/members/suggestion';
import { useConfig, useMembers } from '~/context';
import { useDevice, useFormState, useStrf } from '~/hooks';
import { isBGPStructuredOutput, isStringOutput } from '~/types';

type Route = StructuredResponse['routes'][number];

type Verdict = 'running' | 'route' | 'default' | 'none' | 'failed' | 'other';

interface Finding {
  verdict: Verdict;
  route: Route | null;
  /** What the location answered instead of routes. */
  message?: string;
}

const COLORS: Record<Verdict, string> = {
  running: 'gray',
  route: 'green',
  default: 'blue',
  none: 'gray',
  failed: 'orange',
  other: 'gray',
};

/** The route the location uses: the most specific of its active routes. */
export function usedRoute(routes: Route[]): Route | null {
  const active = routes.filter(route => route.active);
  const [best = null] = [...(active.length > 0 ? active : routes)].sort(
    (a, b) => prefixLength(b) - prefixLength(a),
  );
  return best;
}

/** What a location's response says about the target. */
export function finding(data: QueryResponse | undefined, isError: boolean): Finding {
  if (data === undefined) {
    return { verdict: isError ? 'failed' : 'running', route: null };
  }
  if (isBGPStructuredOutput(data)) {
    const route = usedRoute(data.output.routes);
    if (route === null) {
      return { verdict: 'none', route };
    }
    // Every address matches a default route: it doesn't say the network knows this one.
    return { verdict: prefixLength(route) === 0 ? 'default' : 'route', route };
  }
  if (data.level === 'success') {
    return { verdict: 'other', route: null };
  }
  // Not "no route": the location may be unavailable, or refuse the target. Its message says.
  return {
    verdict: 'failed',
    route: null,
    message: isStringOutput(data) ? data.output : undefined,
  };
}

/** The fields in which the routes differ, by their accessor. */
export function differences(routes: Route[]): string[] {
  const values: Record<string, (route: Route) => unknown> = {
    prefix: route => route.prefix,
    // A route without an AS path comes from the location's own network, not another origin.
    source_as: route => (route.as_path.length === 0 ? null : route.source_as),
    rpki_state: route => route.rpki_state,
  };
  return Object.entries(values)
    .filter(([, read]) => new Set(routes.map(read).filter(v => v !== null)).size > 1)
    .map(([key]) => key);
}

/** On a portal, compares the route each location of the query uses, one per line. */
export const Comparison = (): JSX.Element | null => {
  const { members, parsedDataFields, web } = useConfig();
  const { text } = web;
  const strF = useStrf();
  const getDevice = useDevice();
  const { data: list } = useMembers();
  const form = useFormState(s => s.form);
  const { queryLocation: locations, queryTarget, queryType, queryVariables } = form;
  // One target only: a line shows one route.
  const isShown = members.enable && locations.length > 1 && queryTarget.length === 1;

  // Reads the queries the results below send, and sends none.
  const queries = useQueries({
    queries: (isShown ? locations : []).map(queryLocation => ({
      queryKey: ['/api/query', { queryLocation, queryTarget, queryType, queryVariables }],
      queryFn: skipToken,
    })),
  });
  const rows = queries.map(({ data, isError }, index) => ({
    id: locations[index],
    device: getDevice(locations[index]),
    data: data as QueryResponse | undefined,
    ...finding(data as QueryResponse | undefined, isError),
  }));

  // Other query types have no route to compare.
  if (!rows.some(row => isBGPStructuredOutput(row.data))) {
    return null;
  }

  const labels: Record<Verdict, string> = {
    running: text.compareRunning,
    route: text.compareRoute,
    default: text.compareDefault,
    none: text.compareNone,
    failed: text.compareFailed,
    other: text.compareOther,
  };
  const header = (key: string) => parsedDataFields.find(field => field[1] === key)?.[0] ?? key;
  const seen = rows.filter(row => row.verdict === 'route').length;

  const found = rows.flatMap(({ id, device, verdict, route }) => {
    const owner = device?.member?.id ?? id;
    const asn = list?.members.find(member => member.id === owner)?.primaryAsn ?? '';
    return verdict === 'route' && route !== null ? [{ owner, asn, route }] : [];
  });
  // Once every location answered: an early suggestion could change.
  const suggestion = rows.some(row => row.verdict === 'running')
    ? null
    : suggest(declaredBy(list, queryTarget[0]), found);
  const reasons = {
    declared: text.suggestDeclared,
    origin: text.suggestOrigin,
    only: text.suggestOnly,
    specific: text.suggestSpecific,
    path: text.suggestPath,
  };
  const nameOf = (owner: string): string =>
    list?.members.find(member => member.id === owner)?.name ?? getDevice(owner)?.name ?? owner;
  const differing = differences(found.map(({ route }) => route));

  return (
    <Box as="section" aria-label={text.compareTitle} my={4} textAlign="left">
      <Flex align="baseline" gap={3} mb={2} wrap="wrap">
        <Heading as="h2" size="md">
          {text.compareTitle}
        </Heading>
        <Text role="status" fontSize="sm">
          {strF(text.compareSeen, { seen, total: rows.length })}
        </Text>
      </Flex>
      {suggestion && (
        <Alert.Root status="info" mb={3}>
          <Alert.Indicator />
          <Alert.Title>
            {text.suggestTitle}: {nameOf(suggestion.owner)}
          </Alert.Title>
          <Alert.Description>
            {strF(reasons[suggestion.reason], {
              member: nameOf(suggestion.owner),
              prefix: suggestion.prefix,
            })}
          </Alert.Description>
        </Alert.Root>
      )}
      {differing.length > 0 && (
        <Alert.Root status="warning" mb={3}>
          <Alert.Indicator />
          <Alert.Title>
            {strF(text.compareDiffers, { fields: differing.map(header).join(', ') })}
          </Alert.Title>
        </Alert.Root>
      )}
      <Table.ScrollArea borderWidth="1px" rounded="lg">
        <Table.Root size="sm">
          <Table.Header>
            <Table.Row>
              <Table.ColumnHeader>{web.text.queryLocation}</Table.ColumnHeader>
              <Table.ColumnHeader>{text.compareStatus}</Table.ColumnHeader>
              {['prefix', 'source_as', 'as_path', 'next_hop', 'rpki_state'].map(key => (
                <Table.ColumnHeader key={key}>{header(key)}</Table.ColumnHeader>
              ))}
            </Table.Row>
          </Table.Header>
          <Table.Body>
            {rows.map(({ id, device, verdict, route, message, data }) => (
              <Table.Row key={id}>
                <Table.ColumnHeader scope="row" whiteSpace="nowrap">
                  {device?.name ?? id}
                  {device?.member && (
                    <Text fontSize="xs" fontWeight="normal" opacity={0.7}>
                      {device.member.name}
                    </Text>
                  )}
                </Table.ColumnHeader>
                <Table.Cell whiteSpace="nowrap">
                  <Badge colorPalette={COLORS[verdict]}>
                    {verdict === 'running' && <Spinner size="xs" />}
                    {labels[verdict]}
                  </Badge>
                </Table.Cell>
                {route === null ? (
                  <Table.Cell colSpan={5} fontSize="sm">
                    {message}
                  </Table.Cell>
                ) : (
                  <>
                    <Table.Cell>
                      <MonoField v={route.prefix} />
                    </Table.Cell>
                    <Table.Cell>
                      <OriginAS asn={route.source_as} asSetOrigin={route.as_set_origin} />
                    </Table.Cell>
                    <Table.Cell>
                      <ASPath
                        active={false}
                        path={route.as_path}
                        asnOrgs={isBGPStructuredOutput(data) ? data.output.asn_organizations : {}}
                      />
                    </Table.Cell>
                    <Table.Cell>
                      <NextHop
                        ip={route.next_hop}
                        asn={route.next_hop_asn}
                        org={route.next_hop_org}
                        country={route.next_hop_country}
                      />
                    </Table.Cell>
                    <Table.Cell>
                      <RPKIState state={route.rpki_state} active={false} />
                    </Table.Cell>
                  </>
                )}
              </Table.Row>
            ))}
          </Table.Body>
        </Table.Root>
      </Table.ScrollArea>
    </Box>
  );
};
