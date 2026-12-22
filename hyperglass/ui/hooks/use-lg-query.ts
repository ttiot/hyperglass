import type {
  QueryFunction,
  QueryFunctionContext,
  QueryObserverResult,
  UseQueryOptions,
} from '@tanstack/react-query';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { useCallback, useEffect, useMemo, useRef } from 'react';
import { useConfig } from '~/context';
import type { FormQuery } from '~/types';
import { fetchWithTimeout } from '~/util';
import { useDevice } from './use-device';
import { useFormState } from './use-form-state';

type LGQueryKey = [string, FormQuery];

/**
 * Most enrichment polls for one result, one a second. Enrichment ends within its WHOIS and
 * PTR timeouts, well inside this, so a result still `pending` after it is stuck.
 */
const MAX_ENRICHMENT_POLLS = 120;

type LGQueryOptions = Omit<
  UseQueryOptions<QueryResponse, Response | QueryResponse | Error, QueryResponse, LGQueryKey>,
  | 'queryKey'
  | 'queryFn'
  | 'gcTime'
  | 'refetchOnWindowFocus'
  | 'refetchInterval'
  | 'refetchOnMount'
  | 'refetchOnReconnect'
  | 'retry'
  | 'retryOnMount'
>;

/** What a requery got back, for the requery button's cooldown. */
export interface RequeryOutcome {
  /** The server answered from its cache: a forced request was inside the cooldown. */
  cached: boolean;
  /** `refreshAt` of the response; `null` for a failed request. */
  refreshAt: number | null;
}

export type LGQueryResult = QueryObserverResult<QueryResponse, Response | QueryResponse | Error> & {
  /**
   * Run the query again. With `cache.refresh.enable`, this one request is sent with
   * `force`, so the server runs it on the device instead of answering from its cache
   * (unless the cooldown of `refreshAt` is running).
   */
  requery(): Promise<RequeryOutcome>;
  /**
   * When a forced request would run on the device, in milliseconds since the epoch: the
   * last response's `refresh_in` after it arrived. `null` when refresh is disabled or the
   * last response didn't say, such as an error.
   */
  refreshAt: number | null;
  /**
   * When the server's cached copy of the last response expires, in milliseconds since the
   * epoch: its `cache_expires_in` after it arrived. `null` when the response didn't say,
   * such as an error, or the cache entry was gone or had no expiry.
   */
  cacheExpiresAt: number | null;
};

/**
 * Custom hook handle submission of a query to the hyperglass backend.
 */
export function useLGQuery(
  query: FormQuery,
  options: LGQueryOptions = {} as LGQueryOptions,
): LGQueryResult {
  const { requestTimeout, cache, members } = useConfig();
  const getDevice = useDevice();
  // Set for a location of a portal's member: the portal sends its queries to the member.
  const memberId = getDevice(query.queryLocation)?.member?.id;
  // Set by `requery` and read by the next request only. `force` stays out of the query
  // key: `back()`, `reset()` and the enrichment polling rebuild the key from the form
  // values, and a forced result must replace the unforced one under that key.
  const forceNext = useRef(false);

  const runQuery: QueryFunction<QueryResponse, LGQueryKey> = async (
    ctx: QueryFunctionContext<LGQueryKey>,
  ): Promise<QueryResponse> => {
    const [, data] = ctx.queryKey;
    const { queryTarget, queryVariables = {} } = data;
    let [url] = ctx.queryKey;
    let { queryLocation, queryType } = data;
    if (members.enable) {
      // Instances don't know each other's directives, so send the location's own directive
      // of the chosen query type's name. The form's id is the first location's.
      const name = useFormState.getState().getDirective()?.name;
      const own = getDevice(queryLocation)?.directives;
      if (own !== undefined && !own.some(d => d.id === queryType)) {
        queryType = own.find(d => d.name === name)?.id ?? queryType;
      }
    }
    if (memberId !== undefined) {
      url = `/api/members/${memberId}/query`;
      queryLocation = queryLocation.slice(memberId.length + 1);
    }
    const force = forceNext.current;
    forceNext.current = false;
    const res = await fetchWithTimeout(
      url,
      {
        method: 'POST',
        headers: { 'content-type': 'application/json' },
        body: JSON.stringify({
          queryLocation,
          queryTarget,
          queryType,
          queryVariables,
          ...(force ? { force: true } : {}),
        }),
        mode: 'cors',
        // React Query aborts this signal when the query is cancelled, such as when the last
        // component using it unmounts.
        signal: ctx.signal,
      },
      requestTimeout * 1000,
    );
    try {
      const data = await res.json();
      return data;
    } catch (err) {
      throw new Error(res.statusText);
    }
  };

  const queryClient = useQueryClient();
  const { queryLocation, queryTarget, queryType, queryVariables } = query;
  const pollKey = useMemo<LGQueryKey>(
    () => ['/api/query', { queryLocation, queryTarget, queryType, queryVariables }],
    [queryLocation, queryTarget, queryType, queryVariables],
  );
  const result = useQuery<
    QueryResponse,
    Response | QueryResponse | Error,
    QueryResponse,
    LGQueryKey
  >({
    queryKey: ['/api/query', query],
    queryFn: runQuery,
    // Don't refetch when window refocuses.
    refetchOnWindowFocus: false,
    // Don't automatically refetch query data (queries should be on-off).
    refetchInterval: false,
    // Don't refetch on component remount.
    refetchOnMount: false,
    // Each request can run the command on the device again, so don't resend a query that has
    // failed or finished on our own; requerying is left to the user. A timeout or network
    // error usually means the device or server is already struggling.
    // Don't retry a failed query.
    retry: false,
    // Don't refetch when the browser comes back online after a network drop.
    refetchOnReconnect: false,
    // Don't refetch a failed query when a component using it mounts again.
    retryOnMount: false,
    ...options,
  });

  useEffect(() => {
    const resultData = result.data;
    const enrichmentId = resultData?.id;
    const generation = resultData?.enrichment_generation;
    if (!resultData || !enrichmentId || resultData.enrichment !== 'pending') {
      return undefined;
    }

    const base = memberId === undefined ? '/api/query' : `/api/members/${memberId}/query`;
    const controller = new AbortController();
    let polling = false;
    let polls = 0;
    const poll = async (): Promise<void> => {
      if (polling) {
        return;
      }
      polling = true;
      polls += 1;
      if (polls >= MAX_ENRICHMENT_POLLS) {
        window.clearInterval(interval);
      }
      try {
        const response = await fetch(`${base}/${encodeURIComponent(enrichmentId)}/enrichment`, {
          signal: controller.signal,
          cache: 'no-store',
        });
        // The server does not register the endpoint, so no poll can succeed.
        if (response.status === 404) {
          window.clearInterval(interval);
          return;
        }
        if (!response.ok) {
          return;
        }

        const update = (await response.json()) as {
          status: QueryResponse['enrichment'] | 'not_found';
          output?: QueryResponse['output'];
          enrichment_generation?: QueryResponse['enrichment_generation'];
        };
        if (update.status === 'not_found') {
          window.clearInterval(interval);
          return;
        }
        if (
          controller.signal.aborted ||
          (update.status === 'pending' && update.output === undefined)
        ) {
          return;
        }
        const enrichment = update.status;

        const current = queryClient.getQueryData<QueryResponse>(pollKey);
        if (
          !current ||
          current.id !== enrichmentId ||
          current.enrichment_generation !== generation ||
          (update.enrichment_generation ?? null) !== (generation ?? null)
        ) {
          return;
        }
        const updated = {
          ...current,
          enrichment,
          ...(update.output === undefined ? {} : { output: update.output }),
        };
        // Keep the time the response arrived: the cooldown of `refreshAt` counts from it.
        queryClient.setQueryData<QueryResponse>(pollKey, updated, {
          updatedAt: queryClient.getQueryState(pollKey)?.dataUpdatedAt,
        });
        if (queryClient.getQueryData(pollKey) !== current) {
          useFormState.getState().addResponse(queryLocation, updated);
        }
      } catch (error) {
        if (!controller.signal.aborted) {
          console.error('Failed to poll query enrichment', error);
        }
      } finally {
        polling = false;
      }
    };

    const interval = window.setInterval(() => void poll(), 1000);
    void poll();
    return () => {
      controller.abort();
      window.clearInterval(interval);
    };
  }, [
    memberId,
    pollKey,
    queryLocation,
    queryClient,
    result.data?.enrichment,
    result.data?.id,
    result.data?.enrichment_generation,
  ]);

  const { refetch } = result;
  const refreshEnabled = cache.refresh.enable;
  // From the server's `refresh_in`, counted on this browser's clock from when the response
  // arrived, so the two clocks don't need to agree.
  const refreshAtOf = useCallback(
    (data: QueryResponse | undefined, updatedAt: number): number | null => {
      const refreshIn = data?.refresh_in;
      return refreshEnabled && typeof refreshIn === 'number' ? updatedAt + refreshIn * 1000 : null;
    },
    [refreshEnabled],
  );

  const requery = useCallback(async (): Promise<RequeryOutcome> => {
    forceNext.current = refreshEnabled;
    const next = await refetch();
    if (next.isError) {
      return { cached: false, refreshAt: null };
    }
    return {
      cached: next.data?.cached === true,
      refreshAt: refreshAtOf(next.data, next.dataUpdatedAt),
    };
  }, [refetch, refreshEnabled, refreshAtOf]);

  const refreshAt = refreshAtOf(result.data, result.dataUpdatedAt);
  // Counted from when the response arrived, like `refreshAt`, so a result rendered again
  // later (a reopened accordion, a remount) counts down from the same moment.
  const cacheExpiresIn = result.data?.cache_expires_in;
  const cacheExpiresAt =
    typeof cacheExpiresIn === 'number' ? result.dataUpdatedAt + cacheExpiresIn * 1000 : null;

  return { ...result, requery, refreshAt, cacheExpiresAt };
}
