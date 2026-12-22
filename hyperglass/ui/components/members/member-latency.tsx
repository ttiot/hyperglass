import { Box, Button, Flex, Heading, Table } from '@chakra-ui/react';
import { useEffect, useRef, useState } from 'react';
import { useConfig } from '~/context';
import { fetchWithTimeout } from '~/util';
import { referenceLocations } from './member-lookup';

import type { Device, MemberList } from '~/types';

/** Milliseconds, or `null` when there is no result. A missing pair has not been measured. */
type Results = Record<string, number | null>;

/** The average round-trip time in a device's ping output, in milliseconds. */
export function averageLatency(output: string): number | null {
  // Linux, Juniper, Arista, Cisco and Huawei: `min/avg/max = 1/2/3 ms`.
  const slashed = /min\/avg\/max[^=\n]*=\s*[\d.]+\s*\/\s*([\d.]+)/i.exec(output);
  if (slashed !== null) {
    return Number(slashed[1]);
  }
  // MikroTik: `avg-rtt=1ms234us`, or an older `avg-rtt=1ms`.
  const mikrotik = [...output.matchAll(/avg-rtt=(?:(\d+)s)?(?:([\d.]+)ms)?(?:(\d+)us)?/g)].at(-1);
  if (mikrotik !== undefined && mikrotik.slice(1).some(part => part !== undefined)) {
    const [s, ms, us] = mikrotik.slice(1).map(part => Number(part ?? 0));
    return s * 1000 + ms + us / 1000;
  }
  return null;
}

/** Measures the latency from each member to the address of the others. */
export const MemberLatency = (props: { list: MemberList }): JSX.Element | null => {
  const {
    members: { latency },
    requestTimeout,
    web: { text },
  } = useConfig();
  const [results, setResults] = useState<Results>({});
  const [running, setRunning] = useState(false);
  const controller = useRef<AbortController | null>(null);

  // Send no further query once the page is closed.
  useEffect(() => () => controller.current?.abort(), []);

  const sources = latency === null ? [] : referenceLocations(props.list, latency);
  const targets = props.list.members.filter(member => member.probe !== null);
  if (!sources.some(source => targets.some(target => target.id !== source.member?.id))) {
    return null;
  }

  async function ping(source: Device, target: string, signal: AbortSignal): Promise<number | null> {
    const member = source.member?.id ?? '';
    try {
      const response = await fetchWithTimeout(
        `/api/members/${member}/query`,
        {
          method: 'POST',
          headers: { 'content-type': 'application/json' },
          body: JSON.stringify({
            queryLocation: source.id.slice(member.length + 1),
            queryTarget: [target],
            queryType: source.directives.find(d => d.name === latency)?.id,
            queryVariables: {},
          }),
          signal,
        },
        requestTimeout * 1000,
      );
      const { output } = (await response.json()) as QueryResponse;
      return response.ok && typeof output === 'string' ? averageLatency(output) : null;
    } catch {
      return null;
    }
  }

  async function measure(): Promise<void> {
    const current = new AbortController();
    controller.current = current;
    setRunning(true);
    setResults({});
    await Promise.all(
      sources.map(async source => {
        // One at a time on a device.
        for (const target of targets) {
          if (current.signal.aborted) {
            return;
          }
          if (target.id !== source.member?.id && typeof target.probe === 'string') {
            const value = await ping(source, target.probe, current.signal);
            setResults(known => ({ ...known, [`${source.id} ${target.id}`]: value }));
          }
        }
      }),
    );
    if (!current.signal.aborted) {
      setRunning(false);
    }
  }

  function cell(source: Device, target: string): string {
    if (source.member?.id === target) {
      return '–';
    }
    const value = results[`${source.id} ${target}`];
    if (value === undefined) {
      return running ? '…' : '';
    }
    return value === null ? text.latencyNone : `${value.toFixed(1)} ms`;
  }

  return (
    <Box as="section" aria-label={text.latencyTitle} mt={10} textAlign="left">
      <Flex align="center" gap={4} mb={3} wrap="wrap">
        <Heading as="h2" size="md">
          {text.latencyTitle}
        </Heading>
        <Button size="sm" variant="outline" loading={running} onClick={() => void measure()}>
          {text.latencyRun}
        </Button>
      </Flex>
      <Table.ScrollArea borderWidth="1px" rounded="lg" aria-busy={running}>
        <Table.Root size="sm">
          <Table.Header>
            <Table.Row>
              <Table.ColumnHeader>{text.latencyFrom}</Table.ColumnHeader>
              {targets.map(target => (
                <Table.ColumnHeader key={target.id} textAlign="right">
                  {target.name}
                </Table.ColumnHeader>
              ))}
            </Table.Row>
          </Table.Header>
          <Table.Body>
            {sources.map(source => (
              <Table.Row key={source.id}>
                <Table.ColumnHeader scope="row">{source.member?.name}</Table.ColumnHeader>
                {targets.map(target => (
                  <Table.Cell key={target.id} textAlign="right" whiteSpace="nowrap">
                    {cell(source, target.id)}
                  </Table.Cell>
                ))}
              </Table.Row>
            ))}
          </Table.Body>
        </Table.Root>
      </Table.ScrollArea>
    </Box>
  );
};
