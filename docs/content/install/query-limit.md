## Query Rate Limit

`POST /api/query` needs no authentication, and a query that is not in the cache runs on a device. A client can send any number of queries, and varying the target or query type keeps them out of the cache. `query_limit` limits how many queries each client, and all clients together, can send. It is off by default.

| Parameter                  | Type    | Default | Description                                                                 |
| :------------------------- | :------ | :------ | :-------------------------------------------------------------------------- |
| `query_limit.enable`       | Boolean | `false` | Count queries and answer those over the limit with HTTP 429.                |
| `query_limit.client_limit` | Integer | 30      | Queries per window from one client: an IPv4 address or an IPv6 /64. Each selected location is one query. |
| `query_limit.global_limit` | Integer | 300     | Queries per window from all clients together.                               |
| `query_limit.window`       | Integer | 60      | Length of the counting window, in seconds, up to 2592000 (30 days). Also sent as `Retry-After`. |

### Example

```yaml title="config.yaml"
query_limit:
    enable: true
    client_limit: 30
    global_limit: 300
    window: 60
```

### What is counted

- Each location is one query. The UI sends one `POST /api/query` per selected location, so a submission with 10 locations uses 10 queries of the client's quota. Size `client_limit` for the number of locations a visitor can select: with the default of 30 and 10 locations, a visitor can submit about three times a minute.
- Every query that passes validation counts, including queries answered from the cache. Otherwise a client could get past the limit by mixing cached and uncached queries.
- A request rejected by validation, such as a malformed body, an unknown location or query type, or an invalid target, does not count.
- Each counter starts with the first query after the previous window ended, and is shared by all workers through Redis. The client and global counters have separate windows.
- A query over the limit is not counted and never reaches a device or the cache.

### Over the limit

The query gets HTTP 429 with a `Retry-After` header set to `window`, which is the longest a client waits for its counter to restart. The body has the same shape as other errors, so the UI shows it in the result like any other error:

```json
{ "output": "Too many requests. Please try again later.", "level": "warning", "keywords": [] }
```

The text is [`messages.rate_limited`](../configure/config/messages.md). With [metrics](monitoring.md) enabled, each rejected query counts in `hyperglass_query_errors_total` with `reason="rate_limited"`.

If Redis is unreachable, the limit is not checked and the query goes on. It then gets the 503 that every request gets while Redis is down; the limit does not turn an outage into 429s.

### How clients are identified

A client is the address the request comes from, with IPv6 addresses counted per /64, because a host usually controls its whole /64 and could otherwise multiply its quota by changing addresses. An IPv4 address carried in IPv6 (`::ffff:192.0.2.1`) counts as the IPv4 address. Addresses are hashed before they are stored in Redis.

Behind a reverse proxy or CDN, every request comes from the proxy, so all visitors would share one client quota. List the proxy in `web.client_ip.trusted_proxies`, and set `web.client_ip.header` if a CDN is in front of it, so Hyperglass reads the visitor's address from the forwarding header. Hyperglass reads forwarding headers only from those proxies; a client that connects directly cannot choose its identity with a header. See [Client Address](../configure/config/web-ui.md#client-address).

### Other routes

`query_limit` covers `POST /api/query` only, because it is the only route that reaches devices. To limit the other routes (`/api/info`, `/api/devices`, `/api/queries` and the UI's static files), use the rate limiting of your [reverse proxy](reverse-proxy.md#rate-limiting), such as `limit_req` in NGINX or the third-party `rate_limit` module for Caddy. The server-side lookups `/api/dns` and `/api/aspath/enrich` have their own limits, in `web.server_lookups`.

## Device Session Limit

The rate limit counts queries, not what they cost a router. A few slow queries can hold every VTY line of a device, and lock out the people who operate it. `max_device_sessions` limits how many sessions Hyperglass has open on one device at once. There is no limit by default.

| Parameter             | Where          | Type    | Default               | Description                                               |
| :-------------------- | :------------- | :------ | :-------------------- | :-------------------------------------------------------- |
| `max_device_sessions` | `config.yaml`  | Integer | No limit              | Most sessions open at once on each device.                |
| `max_sessions`        | `devices.yaml` | Integer | `max_device_sessions` | The limit of one device, higher or lower than the global one. |

```yaml title="config.yaml"
max_device_sessions: 3
```

```yaml title="devices.yaml"
devices:
    - name: Small Router
      address: 192.0.2.1
      platform: cisco_ios
      max_sessions: 1
      credential:
          username: you
          password: your password
```

- All workers share the limit through Redis. Hyperglass instances that use different Redis databases do not.
- The limit belongs to the device's address and port, and to its SSH proxy if it has one. Entries for the VRFs of one router share its sessions; if their `max_sessions` differ, each query uses the limit of its own entry.
- A query that finds no free session waits for one, up to half of `request_timeout`. Waiting queries are not served in order. After that the query gets HTTP 503 with [`messages.device_busy`](../configure/config/messages.md), and never reaches the device. With [metrics](monitoring.md) enabled, it counts in `hyperglass_query_errors_total` with `reason="device_busy"`.
- A session counts until it ends. The request timeout stops waiting for a device that hangs but can't close its session, which keeps counting until the SSH library gives up on it.
- If a worker dies during a session, that session stops counting after twice `request_timeout` plus 30 seconds.
- If Redis fails when a query asks for a session, the query runs without the limit, and Hyperglass logs a warning.
- `hyperglass onboard` commands do not count.

Answers from the cache open no session, and [identical queries](caching.md#identical-queries) sent at the same time open one.
