---
title: Complete Configuration Reference
description: Comprehensive documentation for all config.yaml parameters with examples
---


# Complete Configuration Reference

This is a comprehensive reference for all available configuration options in Hyperglass. Write the configuration in YAML and save it as `config.yaml` in the Hyperglass application directory (default `/etc/hyperglass`). Hyperglass also reads `config.yml`, `config.json`, `config.toml` and `config.py`. Unknown keys fail validation, except under `logging.http`, which accepts extra keys.

## Top-Level Parameters

These parameters are configured at the root level of your `config.yaml` file.

### Basic Site Information

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `site_title` | String | `Hyperglass` | The name of your Hyperglass site. Used in HTML `<title>` tags and API documentation. |
| `org_name` | String | `Beloved Hyperglass User` | Your organization's name. Used in UI, API documentation, and HTML meta tags for SEO. |
| `site_description` | String | `{org_name} Network Looking Glass` | Short description of your site. Used for HTML meta description tag. `{org_name}` is automatically replaced. |
| `primary_asn` | String/Integer | `65001` | Your network's primary ASN. Hyperglass stores it as a string. Used for defaults like subtitle and PeeringDB URL. |

#### Example: Basic Site Configuration
```yaml title="config.yaml"
site_title: "ACME Networks Looking Glass"
org_name: "ACME Networks Inc."
site_description: "Network diagnostic tools for ACME Networks AS65000"
primary_asn: 65000
```

### System Parameters

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `request_timeout` | Integer | `90` | Global timeout in seconds for all requests. Frontend uses this exact value; backend uses value minus 1 second. |
| `max_targets` | Integer | `10` | Most targets one query can include for a directive with `multiple`. From 1 to 100. |
| `fake_output` | Boolean | `false` | Enable fake static output for development/testing purposes. |
| `cors_origins` | Array | `[]` | List of allowed CORS hosts. By default, no CORS hosts are allowed. |
| `plugins` | Array | `[]` | File names of common [plugins](../extend/plugins.md) in the `plugins` folder of the application directory. The file extension is optional. Hyperglass ignores names with no matching file. |

#### Example: System Configuration
```yaml title="config.yaml"
request_timeout: 120
max_targets: 10
fake_output: false  # Set to true for testing
cors_origins:
  - "https://network-tools.example.com"
  - "https://monitoring.example.com"
plugins:
  - "custom_validation.py"  # /etc/hyperglass/plugins/custom_validation.py
```

---

## Cache Configuration

Controls how Hyperglass caches query responses to improve performance.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `cache.timeout` | Integer | `120` | Cache timeout in seconds. How long responses are cached. |
| `cache.show_text` | Boolean | `true` | Whether to show cached results with an icon and a countdown of the time the cache entry has left. |
| `cache.refresh.enable` | Boolean | `false` | Let a query sent with `force` run a cached query on the device again. The UI's requery button then sends `force`. See [Forced refresh](../install/caching.md#forced-refresh). |
| `cache.refresh.min_interval` | Integer | `30` | Minimum seconds between runs of one query through `force`. Must be greater than 0 and less than `cache.timeout` when refresh is enabled. |

#### Example: Cache Configuration
```yaml title="config.yaml"
cache:
  timeout: 300      # Cache for 5 minutes
  show_text: true   # Show "Results cached for X seconds" to users
  refresh:
    enable: true      # Let requests sent with `force` bypass the cache
    min_interval: 30  # At most one forced run of a query starts every 30 seconds
```

---

## Query Rate Limit

Limits how many queries each client, and all clients together, can send to `POST /api/query`. Off by default. See [Query Rate Limit](../install/query-limit.md).

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `query_limit.enable` | Boolean | `false` | Count queries and answer those over the limit with HTTP 429. |
| `query_limit.client_limit` | Integer | `30` | Queries per window from one client: an IPv4 address or an IPv6 /64. Each selected location is one query. |
| `query_limit.global_limit` | Integer | `300` | Queries per window from all clients together. |
| `query_limit.window` | Integer | `60` | Length of the counting window, in seconds, up to 2592000 (30 days). Also sent as `Retry-After`. |

#### Example: Query Rate Limit
```yaml title="config.yaml"
query_limit:
  enable: true
  client_limit: 30   # 30 queries a minute per IPv4 address or IPv6 /64
  global_limit: 300  # 300 queries a minute from everyone
  window: 60
```

---

## Device Session Limit

Limits how many sessions Hyperglass has open on one device at once, across all workers. A device's `max_sessions` overrides it. See [Device Session Limit](../install/query-limit.md#device-session-limit).

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `max_device_sessions` | Integer | No limit | Most sessions open at once on each device. A query that finds none free waits, then gets HTTP 503. |

#### Example: Device Session Limit
```yaml title="config.yaml"
max_device_sessions: 3
```

---

## SSH Host Keys

How Hyperglass checks the identity of devices and SSH proxies before it logs in. See [SSH Host Keys](../configure/config/ssh-host-keys.md).

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `ssh_host_keys.mode` | String | `ignore` | `ignore`, `accept_new` or `strict`. |
| `ssh_host_keys.file` | String | `known_hosts` in the application directory | OpenSSH known hosts file. A relative path starts from the application directory. |

#### Example: SSH Host Keys
```yaml title="config.yaml"
ssh_host_keys:
  mode: strict
```

---

## Share Snapshots

Lets visitors copy a cached query result into a snapshot that anyone with its link can read until it expires. Off by default. See [Share Snapshots](../configure/config/share.md).

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `share.enable` | Boolean | `false` | Register `POST /api/share`, `GET /api/share/{id}` and `DELETE /api/share/{id}`, and show a [Share button](../configure/config/share.md#the-share-button) on results. Sent to the UI. |
| `share.remember_links` | Boolean | `true` | Keep the links a browser creates, with their delete tokens, in its local storage (`hyperglass.shares`), to copy or delete later under ["Your shared links"](../configure/config/share.md#your-shared-links). With `false`, they are kept in the page's memory only, until it is closed or reloaded, and a browser deletes its stored links when it loads the page. Turn it off on kiosks and shared terminals. Sent to the UI. |
| `share.timeout` | Integer | `2592000` | Seconds a snapshot is kept when the request doesn't choose (`expiresIn`). Must be one of `share.timeout_choices`. Reading a snapshot doesn't extend it. |
| `share.max_timeout` | Integer | `7776000` | The longest a visitor can choose, from `60` to `31536000` (1 year). Longer `timeout_choices` are dropped. Lowering it doesn't shorten existing snapshots; delete them with `hyperglass share delete` or `hyperglass share clear`. Set below `timeout`, Hyperglass doesn't start (even with sharing off) until `timeout` is one of the remaining choices. |
| `share.timeout_choices` | List of Integers | `[604800, 2592000, 7776000]` | Times, in seconds, a visitor can choose to keep a snapshot for (7, 30 and 90 days). Sent to the UI with `share.timeout`. |
| `share.max_entries` | Integer | `1000` | Live snapshots from all clients together. When full, new shares get HTTP 503; none is deleted to make room. |
| `share.max_size` | Integer | `262144` | Bytes of one snapshot. Larger results get HTTP 413. |
| `share.quota.client_limit` | Integer | `10` | Shares per window from one client: an IPv4 address or an IPv6 /64. |
| `share.quota.global_limit` | Integer | `100` | Shares per window from all clients together. |
| `share.quota.window` | Integer | `3600` | Length of the share counting window, in seconds, up to 2592000. Also sent as `Retry-After`. |
| `share.read_quota.client_limit` | Integer | `60` | Snapshot reads and delete requests per window from one client. |
| `share.read_quota.global_limit` | Integer | `1200` | Snapshot reads and delete requests per window from all clients together. |
| `share.read_quota.window` | Integer | `60` | Length of the read counting window, in seconds, up to 2592000. Also sent as `Retry-After`. |

#### Example: Share Snapshots
```yaml title="config.yaml"
share:
  enable: true
  timeout: 86400            # one day unless the visitor picks another choice
  max_timeout: 604800       # at most a week
  timeout_choices: [86400, 604800]
  max_entries: 500          # at most 500 x 256 KiB = 125 MiB of snapshots
```

---

## API Documentation Configuration

Controls the automatically generated API documentation. Hyperglass serves it at `docs.path`.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `docs.enable` | Boolean | `false` | Enable or disable API documentation. |
| `docs.path` | String | `/api/docs` | HTTP path where API documentation is accessible. Must start with `/`. |
| `docs.title` | String | `{site_title} API Documentation` | API documentation title. `{site_title}` is automatically replaced. |
| `docs.description` | String | `""` | Description appearing below the API documentation title. |
| `docs.base_url` | URL | `https://lg.example.net` | Server URL for request samples. Unset, the documentation uses the host that serves it. |

### API Endpoint Documentation

`docs.query`, `docs.devices`, `docs.queries` and `docs.info` set the documentation for the matching endpoint. Each one takes `title` (the section heading), `description` (the endpoint detail) and `summary` (shown beside the path). If you set one of these objects, set all three keys.

| Parameter | Default `title` | Default `summary` |
| :-------- | :-------------- | :---------------- |
| `docs.query` | `Submit Query` | `Query the Looking Glass` |
| `docs.devices` | `Devices` | `Devices List` |
| `docs.queries` | `Supported Queries` | `Query Types` |
| `docs.info` | `System Information` | `System Information` |

#### Example: API Documentation Configuration
```yaml title="config.yaml"
docs:
  enable: true
  path: "/api/docs"
  title: "ACME Networks Looking Glass API"
  description: "RESTful API for network diagnostic queries"
```

---

## Logging & Webhooks Configuration

Controls log output, file logging, syslog, and HTTP webhooks for query notifications.

### File Logging

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `logging.directory` | Path | `/tmp` | Directory where log files are stored. The directory must exist. |
| `logging.format` | String | `text` | Log format: `text` or `json`. |
| `logging.max_size` | Size | `50MB` | Maximum log file size before rotation. |
| `logging.session_log` | Boolean | `false` | Write each SSH session to `<directory>/<device id>-<YYYYMMDD>.log`. Netmiko redacts the device password and secret. |

### Query Samples

Write each query's request, raw device output and parsed result as one JSON line. Raw output can contain internal addresses and communities.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `logging.samples.enable` | Boolean | `false` | Write query samples. |
| `logging.samples.path` | Path | `<directory>/hyperglass_query_log.jsonl` | Output file. |
| `logging.samples.include_raw` | Boolean | `true` | Include the raw device output. |
| `logging.samples.include_parsed` | Boolean | `true` | Include the parsed result. |
| `logging.samples.max_size` | Size | `50MB` | File size at which the file rotates to `<name>.1`. |
| `logging.samples.backup_count` | Integer | `1` | Rotated files kept, `<name>.1` (newest) to `<name>.<backup_count>`. Minimum `1`. |

### Syslog

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `logging.syslog.enable` | Boolean | `true` | Enable syslog logging. |
| `logging.syslog.host` | String | | Required. Syslog server hostname or IP address. |
| `logging.syslog.port` | Integer | `514` | Syslog server port. |

### HTTP Webhooks

Send query notifications to external systems (Slack, Teams, custom endpoints).

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `logging.http.enable` | Boolean | `true` | Enable HTTP webhook logging. |
| `logging.http.provider` | String | `generic` | Webhook provider: `slack`, `msteams`, or `generic`. |
| `logging.http.host` | URL | | Required. Webhook endpoint URL. |
| `logging.http.verify_ssl` | Boolean | `true` | Verify SSL certificates for HTTPS webhooks. |
| `logging.http.timeout` | Number | `5.0` | Webhook request timeout in seconds. |
| `logging.http.headers` | Object | `{}` | Custom HTTP headers to send with webhooks. |
| `logging.http.params` | Object | `{}` | Custom URL parameters to send with webhooks. |

#### Authentication for HTTP Webhooks

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `logging.http.authentication.mode` | String | `basic` | Authentication mode: `basic` or `api_key`. |
| `logging.http.authentication.username` | String | | Username for basic authentication. |
| `logging.http.authentication.password` | String | | Required when `authentication` is set. Password for basic auth or API key value. |
| `logging.http.authentication.header` | String | `x-api-key` | Header name for API key authentication. |

#### Example: Complete Logging Configuration
```yaml title="config.yaml"
logging:
  directory: "/var/log/hyperglass"
  format: "json"
  max_size: "100MB"

  # Send logs to syslog server
  syslog:
    enable: true
    host: "syslog.example.com"
    port: 514

  # Send query notifications to Slack
  http:
    enable: true
    provider: "slack"
    host: "https://hooks.slack.com/services/YOUR/WEBHOOK/URL"
    timeout: 10.0
    verify_ssl: true
```

#### Example: Custom Webhook with API Key
```yaml title="config.yaml"
logging:
  http:
    enable: true
    provider: "generic"
    host: "https://monitoring.example.com/webhook"
    authentication:
      mode: "api_key"
      password: "your-secret-api-key"
      header: "Authorization"
    headers:
      "Content-Type": "application/json"
      "User-Agent": "hyperglass-webhook"
```

---

## Metrics Configuration

Exposes [Prometheus](https://prometheus.io) metrics. See [Health & Monitoring](../install/monitoring.md) for the metric names and labels.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `metrics.enable` | Boolean | `false` | Expose Prometheus metrics. The endpoint is unauthenticated. |
| `metrics.path` | String | `/metrics` | Path at which metrics are exposed. |

#### Example: Metrics Configuration
```yaml title="config.yaml"
metrics:
  enable: true
  path: "/metrics"
```

---

## Messages Configuration

Customize error messages and user-facing text shown in the UI and API responses.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `messages.no_input` | String | `{field} must be specified.` | Shown when required field is missing. `{field}` shows field name. |
| `messages.target_not_allowed` | String | `{target} is not allowed.` | Shown when query target is denied by rules. `{target}` shows denied target. |
| `messages.feature_not_enabled` | String | `{feature} is not enabled.` | Deprecated. Accepted but not displayed. Setting it logs a warning at startup. No removal release is scheduled. |
| `messages.invalid_input` | String | `{target} is not valid.` | Shown for invalid query target values. `{target}` shows invalid input. |
| `messages.invalid_query` | String | `{target} is not a valid {query_type} target.` | Deprecated. Accepted but not displayed. Setting it logs a warning at startup. No removal release is scheduled. |
| `messages.invalid_field` | String | `{input} is an invalid {field}.` | Deprecated. Accepted but not displayed. Setting it logs a warning at startup. No removal release is scheduled. |
| `messages.general` | String | `Something went wrong.` | Generic error message for unexpected errors. |
| `messages.not_found` | String | `{type} '{name}' not found.` | Shown when configuration object doesn't exist. |
| `messages.request_timeout` | String | `Request timed out.` | Shown when request exceeds timeout limit. |
| `messages.connection_error` | String | `Error connecting to {device_name}: {error}` | Shown for device connection failures. |
| `messages.device_busy` | String | `{device_name} is busy with other queries. Please try again in a moment.` | Shown when a device has as many sessions as its [limit](../install/query-limit.md#device-session-limit) allows. |
| `messages.authentication_error` | String | `Authentication error occurred.` | Shown for device authentication failures. |
| `messages.no_response` | String | `No response.` | Deprecated. Accepted but not displayed. Setting it logs a warning at startup. No removal release is scheduled. |
| `messages.no_output` | String | `The query completed, but no matching results were found.` | Shown for successful queries with empty results. |
| `messages.device_command_error` | String | `The query command failed on {device_name}.` | Shown when a device rejects a command or denies permission to run it. |
| `messages.rate_limited` | String | `Too many requests. Please try again later.` | Shown when a query is over the [query rate limit](../install/query-limit.md). |
| `messages.share_result_expired` | String | `This result is no longer cached. Run the query again to share it.` | Returned with HTTP 404 when a [share](../configure/config/share.md) is requested for a result that is no longer cached. |
| `messages.share_pending` | String | `This result is still being completed. Try again in a moment.` | Returned with HTTP 409 when a share is requested while the result's enrichment is running. |
| `messages.share_not_allowed` | String | `This result can't be shared.` | Returned with HTTP 403 when a share is requested for a directive with `retain: false`. |
| `messages.share_too_large` | String | `This result is too large to share.` | Returned with HTTP 413 when a snapshot would be larger than `share.max_size`. |
| `messages.share_unavailable` | String | `Sharing is unavailable right now. Please try again later.` | Returned with HTTP 503 when `share.max_entries` snapshots exist, or when Redis is full (`maxmemory` with `noeviction`). |
| `messages.share_not_found` | String | `This shared result does not exist or has expired.` | Returned with HTTP 404 for a missing, expired or deleted share, or a wrong delete token. |
| `messages.share_invalid_expiry` | String | `Choose one of the offered times to keep the shared result.` | Returned with HTTP 400 when a share request's `expiresIn` is not one of `share.timeout_choices`. |
| `messages.share_unsupported` | String | `This shared result was saved in a format this version can't show.` | Returned with HTTP 422 for a share stored in a snapshot version this version doesn't read. |

#### Example: Custom Messages
```yaml title="config.yaml"
messages:
  no_input: "Please specify a {field} for your query."
  target_not_allowed: "Sorry, {target} is not permitted by our policy."
  request_timeout: "Your request took too long and was cancelled."
  connection_error: "Unable to reach {device_name}: {error}"
  no_output: "Query executed successfully but returned no results."
```

---

## Structured Output Configuration

Controls how Hyperglass processes and displays structured data from network devices.

### BGP Communities

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `structured.communities.mode` | String | `deny` | How to handle communities: `permit`, `deny`, or `name`. |
| `structured.communities.items` | Array | `[]` | Regular expressions of the communities and extended communities to permit or deny. |
| `structured.communities.names` | Object | `{}` | Map community values to human-readable names. Required, with at least one entry, when `mode` is `name`. |

### RPKI Validation

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `structured.rpki.mode` | String | `router` | RPKI validation source: `router` or `external`. |
| `structured.rpki.backend` | String | `cloudflare` | External RPKI validation backend: `cloudflare` or `routinator`. |
| `structured.rpki.rpki_server_url` | String | `""` | RPKI validation server URL. Required when `backend` is `routinator`. |

### IP Enrichment

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `structured.ip_enrichment.mode` | String | `inline` | `inline` enriches before the response. `async` enriches after the response is returned, and the UI fetches the result from `GET /api/query/{query_id}/enrichment`. That endpoint exists only when a query can defer its enrichment. |
| `structured.ip_enrichment.enrich_traceroute` | Boolean | `false` | Add ASN, organization and IP data to traceroute hops from real-time BGP.tools lookups. |
| `structured.ip_enrichment.enrich_bgproute` | Boolean | `false` | Add ASN and organization data to BGP routes. When `false`, the UI loads enrichment when you view the AS path. |
| `structured.ip_enrichment.whois_host` | String | `bgp.tools` | WHOIS server for ASN, prefix and organization lookups. `/api/aspath/enrich` uses it too. |
| `structured.ip_enrichment.whois_port` | Integer | `43` | TCP port of the WHOIS server. |
| `structured.ip_enrichment.whois_timeout` | Float | `10` | Seconds allowed for a single-address WHOIS lookup. |
| `structured.ip_enrichment.whois_bulk_timeout` | Float | `15` | Seconds allowed for a bulk WHOIS lookup. |
| `structured.ip_enrichment.reverse_dns.workers` | Integer | `4` | PTR lookups in flight at once, per worker process, when filling in missing traceroute hop names. |
| `structured.ip_enrichment.reverse_dns.max_addresses` | Integer | `32` | Most distinct hop addresses looked up for one traceroute. |
| `structured.ip_enrichment.reverse_dns.lookup_timeout` | Float | `1` | Seconds allowed for one PTR lookup. |
| `structured.ip_enrichment.reverse_dns.query_timeout` | Float | `2` | Seconds allowed for all PTR lookups of one traceroute. |

### Structured Table Output

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `structured.enable_for_traceroute` | Boolean | `true` | Set `false` to return text traceroute on every device. Otherwise the device's structured-output setting applies, which is on by default on platforms that have a parser. |
| `structured.enable_for_bgp_route` | Boolean | `true` | Set `false` to return text BGP routes on every device. Otherwise the device's structured-output setting applies, which is on by default on platforms that have a parser. |

#### Example: Structured Output Configuration
```yaml title="config.yaml"
structured:
  communities:
    mode: "name"  # Show human-readable names
    names:
      "65000:100": "Customer Routes"
      "65000:200": "Peer Routes"
      "65000:300": "Upstream Routes"
      "65000:999": "Blackhole"

  rpki:
    mode: "external"     # Use external RPKI validation
    backend: "cloudflare" # Use Cloudflare's RPKI API
```

---

## Web UI Configuration

Extensive customization options for the web interface appearance and behavior.

### Basic Web Settings

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.location_display_mode` | String | `auto` | Location selector style: `auto`, `dropdown`, or `gallery`. |
| `web.locale` | String | `en` | BCP 47 tag of a language, optional script and optional region, such as `fr`, `pt-BR` or `zh-Hant-TW`, for the route table's age column and the date and time in its tooltip (24-hour, always in UTC), on screen and when the table is copied. A region without its own translation uses its language's (`de-LU` uses `de`); without one, both the age and the tooltip are English. |
| `web.my_ip` | String | `server` | How the My IP button finds the visitor's address. `server` reads it from the request to Hyperglass and shows a public address only. `external` looks it up with myip.wtf after the visitor confirms. `off` hides the button. |
| `web.client_ip.header` | String | | Single-address request header that a trusted proxy overwrites, for example `X-Real-IP`, or `CF-Connecting-IP` behind a CDN. When unset, Hyperglass reads `X-Forwarded-For`. |
| `web.client_ip.trusted_proxies` | List of networks | `[]` | Networks of the proxies that connect to Hyperglass. Client address headers are read only from these peers. When empty, the headers are ignored. |
| `web.aspath_enrichment` | Boolean | `false` | Enable `/api/aspath/enrich`, which the AS path view uses to look up ASN names at bgp.tools. |
| `web.server_lookups.timeout` | Integer | `5` | Seconds allowed for one outbound lookup made by `/api/dns` or `/api/aspath/enrich`. |
| `web.server_lookups.max_concurrent` | Integer | `8` | Outbound lookups in flight at once, shared by every worker and both endpoints. Further requests get a 503. |
| `web.server_lookups.dns.resolver` | URL | `https://1.1.1.1/dns-query` | DNS-over-HTTPS JSON endpoint that `/api/dns` asks. |
| `web.server_lookups.dns.client_limit` | Integer | `120` | `/api/dns` requests per minute from one client. Clients are counted per IPv4 address and per IPv6 /64. |
| `web.server_lookups.dns.global_limit` | Integer | `600` | `/api/dns` requests per minute from all clients together. |
| `web.server_lookups.aspath.client_limit` | Integer | `30` | `/api/aspath/enrich` requests per minute from one client. Clients are counted per IPv4 address and per IPv6 /64. |
| `web.server_lookups.aspath.global_limit` | Integer | `120` | `/api/aspath/enrich` requests per minute from all clients together. |
| `web.custom_javascript` | Path | | Path to custom JavaScript file to load. The file must exist. |
| `web.custom_html` | Path | | Path to custom HTML content to display. The file must exist. |
| `web.opengraph.image` | Path | Site logo, else built-in image | OpenGraph image shown when you share a link. Must be `.jpg`, `.jpeg` or `.png`. When unset, the image is built from a custom `web.logo.dark`, or a custom `web.logo.light` if only that one is set. |

### DNS over HTTPS

Controls hostname resolution in the browser using DNS-over-HTTPS.

!!! info

    When users enter hostnames such as `example.com` instead of IP addresses, Hyperglass resolves them to IP addresses with DNS-over-HTTPS. With `cloudflare`, `google` or `custom`, the user's browser sends the lookup to the provider. With `server`, the Hyperglass server resolves the name through `/api/dns`.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.dns_provider.name` | String | `cloudflare` | DNS provider: `cloudflare`, `google`, `server` (resolve through `/api/dns` on the Hyperglass server, which asks `web.server_lookups.dns.resolver`, Cloudflare's public resolver by default), or `custom`. `custom` requires `url`; without it, startup fails. |
| `web.dns_provider.url` | String | Set from `name` | DNS-over-HTTPS endpoint URL. A URL that is not a built-in provider URL sets `name` to `custom`. |

#### Example: DNS Configuration
```yaml title="config.yaml"
web:
  dns_provider:
    name: "cloudflare"  # Privacy-focused option

# Or use a custom DNS resolver:
web:
  dns_provider:
    name: "custom"
    url: "https://dns.example.com/dns-query"
```

### Logo Configuration

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.logo.light` | Path | Built-in logo | Logo image for light theme. The file must exist. |
| `web.logo.dark` | Path | Built-in logo | Logo image for dark theme. The file must exist. |
| `web.logo.favicon` | Path | Built-in icon | Favicon/icon image. The file must exist. |
| `web.logo.width` | String or integer | `50%` | Logo width as a percentage from `1` to `100`. Both `40` and `40%` normalize to `40%`. Pixel values fail validation. |
| `web.logo.height` | String | | Accepted as a percentage from `1` to `100`, but not used by the current UI. |

#### Example: Custom Logo
```yaml title="config.yaml"
web:
  logo:
    light: "/etc/hyperglass/images/company-logo-light.svg"
    dark: "/etc/hyperglass/images/company-logo-dark.svg"
    favicon: "/etc/hyperglass/images/company-icon.svg"
    width: "40%"
```

### Greeting Modal

Show a welcome message or terms of service when users first visit.

!!! info

    The greeting modal is perfect for displaying terms of service, usage policies, or welcome messages. When `required` is set to `true`, users cannot use the looking glass until they acknowledge the greeting.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.greeting.enable` | Boolean | `false` | Enable the greeting modal. |
| `web.greeting.file` | Path | | Path to markdown/text file with greeting content. Required when `enable` is `true`. The file must exist. |
| `web.greeting.title` | String | `Welcome` | Greeting modal title. |
| `web.greeting.button` | String | `Continue` | Greeting acknowledgment button text. |
| `web.greeting.required` | Boolean | `false` | Whether users must acknowledge before using the looking glass. |

#### Example: Terms of Service Greeting
```yaml title="config.yaml"
web:
  greeting:
    enable: true
    title: "Terms of Service"
    file: "/etc/hyperglass/terms-of-service.md"
    button: "I Agree"
    required: true  # Users must agree to proceed
```

### Query History

Each browser keeps its own successful queries and lists them under "Recent queries" on the landing page. See [Query history](../configure/config/web-ui.md#query-history) for what is stored.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.history.enable` | Boolean | `true` | Keep successful queries and their output in the visitor's browser and list them under "Recent queries". Turn it off for kiosks and shared terminals. |
| `web.history.limit` | Integer | `10` | Number of queries each browser keeps, from 1 to 50. The oldest is removed when a new one is saved. |

### Text Customization

Customize almost all text displayed in the user interface.

#### Basic Interface Text

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.text.title` | String | `Hyperglass` | Main title text. Maximum 32 characters. |
| `web.text.subtitle` | String | `Network Looking Glass` | Subtitle text. Maximum 32 characters. |
| `web.text.query_location` | String | `Location` | Label for location/router selection field. |
| `web.text.query_type` | String | `Query Type` | Label for query type selection field. |
| `web.text.all_locations` | String | `All locations` | Checkbox that selects the locations of every group, when there are several. |
| `web.text.query_target` | String | `Target` | Label for target input field. |
| `web.text.target_number` | String | `{field} {number}` | Accessible name of each target's input when a query type takes several targets. `{field}` is `web.text.query_target` and `{number}` the target's position. |
| `web.text.add_target` | String | `Add {field}` | Button that adds a target when a query type takes several targets. `{field}` is `web.text.query_target`. |
| `web.text.remove_target` | String | `Remove {target}` | Accessible name of the button that removes a target. `{target}` is the target's input name (`web.text.target_number`) or the selected option's label. |
| `web.text.no_common_query_types` | String | `{query_location_plural} {locations} have no {query_type_plural} in common.` | Error shown on the location field when the selected locations have no query type in common. `{locations}` is their names, separated by commas. `{query_location_plural}` and `{query_type_plural}` are `web.text.query_location` and `web.text.query_type` with an English plural (`s` added, for example); a translation can write its own words instead. |

#### Title Display Mode

`web.text.title_mode` defaults to `logo_only`.

| Parameter | Value | Description |
| :-------- | :---- | :---------- |
| `web.text.title_mode` | `logo_only` | Show only logo, hide title and subtitle. |
| | `text_only` | Show only title and subtitle, hide logo. |
| | `logo_subtitle` | Show logo and subtitle, hide title. |
| | `all` | Show logo, title, and subtitle. |

#### Hostname Resolution Text

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.text.fqdn_tooltip` | String | `Use {protocol}` | Tooltip for hostname resolution buttons. `{protocol}` shows IPv4/IPv6. |
| `web.text.fqdn_message` | String | `Your browser has resolved {fqdn} to` | Message shown during hostname resolution. When `web.dns_provider.name` is `server`, the default is `Hyperglass has resolved {fqdn} to`. |
| `web.text.fqdn_error` | String | `Unable to resolve {fqdn}` | Error message for failed hostname resolution. |
| `web.text.fqdn_error_button` | String | `Try Again` | Button text for retrying hostname resolution. |

#### "My IP" Feature Text

!!! info

    The "My IP" button automatically detects the user's public IP address and populates it as the query target. This is useful for users who want to test routing or connectivity to their own location.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.text.ip_button` | String | `My IP` | Text for the IP detection button. |
| `web.text.ip_select` | String | `Select an IP Address` | Prompt for IP address selection. |
| `web.text.ip_error` | String | `Unable to determine IP Address` | Error when IP detection fails. |
| `web.text.no_ip` | String | `No {protocol} Address` | Message when specific IP version unavailable. |
| `web.text.ip_lookup_notice` | String | `This sends your IP address to myip.wtf to look it up.` | Notice shown before the lookup when `web.my_ip` is `external`. |
| `web.text.ip_lookup_confirm` | String | `Look up my IP` | Confirm button text when `web.my_ip` is `external`. |

#### Results and Status Text

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.text.cache_prefix` | String | `Results cached for ` | Prefix for cache countdown timer. Hyperglass adds one trailing space. |
| `web.text.cache_icon` | String | `Cached from {time}` | Tooltip for cached result indicator. |
| `web.text.complete_time` | String | `Completed in {seconds}` | Tooltip showing query completion time. |
| `web.text.copy_output` | String | `Copy Output` | Tooltip and accessible name of the button that copies a result. |
| `web.text.reload_query` | String | `Reload Query` | Tooltip and accessible name of the button that runs a query again. |
| `web.text.refresh_cooldown` | String | `Refresh available in {seconds}s` | Shown under a result's header when its requery button is pressed before a forced refresh is allowed, counting down to zero, and announced once to screen readers. `{seconds}` is the time left. Used only with `cache.refresh.enable`. |
| `web.text.view_as_path` | String | `View AS Path` | Tooltip and accessible name of the button that opens the AS path chart. |
| `web.text.submit_query` | String | `Submit Query` | Tooltip and accessible name of the form's submit button. |
| `web.text.reset_form` | String | `Reset` | Accessible name of the button that leaves the results for the form. |
| `web.text.as_path_internal` | String | `Internal` | Tooltip and accessible name of the AS path marker of a locally originated route (an empty AS path). |
| `web.text.as_path_asn` | String | `AS{asn}` | Tooltip of an AS in a route's AS path, and its name in the AS path chart, when its organization isn't known. `{asn}` is the AS number. |
| `web.text.as_path_ixp` | String | `IXP` | Name of an exchange point in the AS path chart when its name isn't known. |
| `web.text.as_path_private` | String | `Private/Unknown` | Name of AS 0 in the AS path chart. |
| `web.text.as_set_origin` | String | `AS_SET` | Origin AS of a route whose AS path ends in an AS_SET, which has no single origin AS, in the route table and the copied text. |
| `web.text.as_set_origin_tooltip` | String | `The AS path ends in an AS_SET: the route has no single origin AS` | Tooltip of `web.text.as_set_origin` in the route table. |
| `web.text.copy_link` | String | `Copy Link` | Tooltip and accessible name of the button that copies a link to the submitted query. |
| `web.text.link_copied` | String | `Link copied` | Confirmation shown and announced after the link is copied. |
| `web.text.query_link` | String | `Link to this query` | Label of the read-only field that shows the link when the browser can't copy it. |
| `web.text.as_path_title` | String | `Path to {target}` | Heading of the AS path chart. `{target}` is replaced with the query target. |
| `web.text.zoom_in` | String | `Zoom In` | Accessible name of the AS path chart's zoom in button. |
| `web.text.zoom_out` | String | `Zoom Out` | Accessible name of the AS path chart's zoom out button. |
| `web.text.fit_nodes` | String | `Fit Nodes` | Accessible name of the AS path chart's button that fits the whole path in view. |
| `web.text.first_page` | String | `First Page` | Accessible name of the table button that shows the first page. |
| `web.text.previous_page` | String | `Previous Page` | Accessible name of the table button that shows the previous page. |
| `web.text.next_page` | String | `Next Page` | Accessible name of the table button that shows the next page. |
| `web.text.last_page` | String | `Last Page` | Accessible name of the table button that shows the last page. |
| `web.text.page_size` | String | `Rows per page` | Accessible name of the table's page size select. |
| `web.text.page_size_option` | String | `Show {count}` | Each option of the table's page size select. `{count}` is replaced with the number of rows. |
| `web.text.page_count` | String | `Page {page} of {pages}` | The table's page count. `{page}` is replaced with the current page and `{pages}` with the number of pages. |

#### Query History Text

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.text.history_title` | String | `Recent queries` | Heading of the list of saved queries on the landing page. |
| `web.text.history_open` | String | `Open` | Tooltip and accessible name of the button that shows a saved query's results. |
| `web.text.history_delete` | String | `Delete` | Tooltip and accessible name of the button that deletes a saved query. |
| `web.text.history_clear_all` | String | `Clear all` | Button that deletes every saved query, and the button that confirms it. |
| `web.text.history_clear_confirm` | String | `Delete all saved queries from this browser?` | Question shown before every saved query is deleted. |
| `web.text.history_clear_cancel` | String | `Cancel` | Button that keeps the saved queries. |
| `web.text.history_back` | String | `Back` | Button that closes an opened saved query. |
| `web.text.history_saved_at` | String | `Saved {time}` | When a query was saved. `{time}` is shown in the viewer's locale and time zone. |
| `web.text.history_rerun` | String | `Run again` | Button that fills the form with a saved query and submits it. |
| `web.text.history_new_target` | String | `New target` | Button that fills the form with a saved query, except its target. |
| `web.text.history_location_unavailable` | String | `No longer available: {locations}` | Shown on the location field when a saved query's locations are no longer configured. `{locations}` is their names. |
| `web.text.history_variable_unavailable` | String | `No longer available: {value}` | Shown on a variable's field when a saved query's value for it is no longer an option. `{value}` is the saved value. |

#### Shared Result Text

Text of the page that shows a [shared result](../configure/config/share.md#the-shared-result-page). A link that doesn't exist (missing, expired or deleted) shows `messages.share_not_found`, one saved in a format this version can't read shows `messages.share_unsupported`, and a rate-limited request shows `messages.rate_limited`.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.text.share_title` | String | `Shared result` | Heading of the shared result page. |
| `web.text.share_loading` | String | `Loading the shared result...` | Shown while the shared result loads. |
| `web.text.share_error` | String | `The shared result could not be loaded. Please try again later.` | Shown when the shared result can't be loaded for any other reason: a server or network error, or a response the page can't read. |
| `web.text.share_result_time` | String | `Result from {time}` | When the shared result was produced. `{time}` is shown in the viewer's locale and time zone. |
| `web.text.share_expires` | String | `Link expires {time}` | When the share link stops working. `{time}` is shown in the viewer's locale and time zone. |
| `web.text.share_run_query` | String | `Run this query` | Button that fills the form with the shared query, for the visitor to submit. |
| `web.text.share_new_query` | String | `New query` | Button that leaves the shared result for an empty form. |

#### Share Button Text

Text of the Share button on each result and of its popover, shown when [sharing](../configure/config/share.md#the-share-button) is enabled. The link is copied with `web.text.copy_link` (confirmed with `web.text.link_copied`) and its expiry shown with `web.text.share_expires`. A refused request shows the matching message: `messages.share_result_expired`, `share_pending`, `share_not_allowed`, `share_too_large`, `share_unavailable`, `share_invalid_expiry`, `share_not_found` (deleting a link the server no longer has; when the link still exists but its token was replaced, `web.text.share_delete_rotated` is shown instead) or `rate_limited`, and `messages.general` for any other failure.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.text.share_result` | String | `Share Result` | Tooltip and accessible name of a result's Share button, and heading of its popover. |
| `web.text.share_keep_for` | String | `Keep for` | Label of the choice of how long the link is kept (`share.timeout_choices`, `share.timeout` selected). |
| `web.text.share_create` | String | `Create Link` | Button that creates the link. |
| `web.text.share_link` | String | `Link to this result` | Label of the read-only field that shows the link. |
| `web.text.share_notice` | String | `Anyone with the link can see this result, including the target.` | Shown under a created link. |
| `web.text.share_delete` | String | `Delete Link` | Button that deletes the link. |
| `web.text.share_deleted` | String | `Link deleted` | Shown and announced once the link is deleted. |
| `web.text.share_earlier_link` | String | `Link to the result from {time}` | Label of a link created for an earlier result of the same query, before it ran again (a forced refresh, or after its cache expired). `{time}` is when that result was produced, in the viewer's locale and time zone. |
| `web.text.share_delete_scope` | String | `You can delete the link from this browser, here or under {shares}, until it expires.` | Shown under the links this browser can delete. `{shares}` is `web.text.shares_title`. The delete token is kept in this browser's storage (`hyperglass.shares`) until the link is deleted, forgotten or expires. |
| `web.text.share_delete_rotated` | String | `This link can't be deleted from this browser any more: the result was shared again elsewhere. It works until it expires.` | Shown in place of **Delete Link** when deleting got HTTP 404 but the link still exists: the same client shared the result again from another page or browser, which replaced the token. |
| `web.text.share_link_expired` | String | `The link has expired.` | Announced when a link expires while the popover is open. |
| `web.text.share_minute` | String | `{count} minute` | A time to keep the link of exactly one minute. |
| `web.text.share_minutes` | String | `{count} minutes` | A time to keep the link in minutes, when it isn't a whole number of hours. `{count}` is the number of minutes, with decimals when it isn't whole. |
| `web.text.share_hour` | String | `{count} hour` | A time to keep the link of exactly one hour. |
| `web.text.share_hours` | String | `{count} hours` | A time to keep the link in hours, when it is a whole number of hours but not of days. |
| `web.text.share_day` | String | `{count} day` | A time to keep the link of exactly one day. |
| `web.text.share_days` | String | `{count} days` | A time to keep the link in days, when it is a whole number of days. |

#### Shared Links Text

Text of "Your shared links", the share links created in this browser, and of the share links of saved queries, shown when [sharing](../configure/config/share.md#your-shared-links) is enabled. Each link is copied with `web.text.copy_link` and deleted with `web.text.share_delete`; its field is labelled `web.text.share_link`, and its times use `web.text.share_result_time` and `web.text.share_expires`.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.text.shares_title` | String | `Your shared links` | Heading of the list of share links created in this browser. |
| `web.text.shares_forget` | String | `Forget` | Button that removes a link this browser can no longer delete (its token was replaced) from the list. |
| `web.text.shares_clear_all` | String | `Forget all` | Button that removes every link from the list, and the button that confirms it. |
| `web.text.shares_clear_confirm` | String | `Forget every shared link in this browser? The links keep working until they expire, and can no longer be deleted from here.` | Question shown before every link is removed from the list. |
| `web.text.shares_clear_cancel` | String | `Cancel` | Button that keeps the links. |
| `web.text.share_delete_scope_page` | String | `You can delete the link from this page until you close or reload it.` | Shown in place of `share_delete_scope` with `share.remember_links: false`, when links are kept in the page's memory only. |
| `web.text.history_shared` | String | `Link shared` | Shown on a saved query whose result has a share link that hasn't expired. |
| `web.text.history_share_kept` | String | `Deleting saved queries doesn't delete their share links: they stay under {shares} and keep working until they expire.` | Shown before every saved query is deleted, when any of them has a share link. `{shares}` is `web.text.shares_title`. |

#### BGP/RPKI Status Text

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.text.rpki_valid` | String | `Valid` | Text for RPKI valid routes. |
| `web.text.rpki_invalid` | String | `Invalid` | Text for RPKI invalid routes. |
| `web.text.rpki_unknown` | String | `No ROAs Exist` | Text for RPKI unknown routes. |
| `web.text.rpki_unverified` | String | `Not Verified` | Text for RPKI unverified routes. |
| `web.text.no_communities` | String | `No Communities` | Text when route has no BGP communities. |
| `web.text.no_ext_communities` | String | `No Extended Communities` | Text when route has no BGP extended communities. |
| `web.text.no_value` | String | `N/A` | Text in a route table cell that has no value. |
| `web.text.weight_low_preferred` | String | `Lower Weight is Preferred` | Tooltip of a route's weight when the device prefers the lower weight. |
| `web.text.weight_high_preferred` | String | `Higher Weight is Preferred` | Tooltip of a route's weight when the device prefers the higher weight. |
| `web.text.route_prefix` | String | `Prefix` | Header of the route table's prefix column, and its label in the copied text. |
| `web.text.route_rpki_state` | String | `RPKI State` | Header of the route table's RPKI state column, and its label in the copied text. |
| `web.text.route_as_path` | String | `AS Path` | Header of the route table's AS path column, and its label in the copied text. |
| `web.text.route_next_hop` | String | `Next Hop` | Header of the route table's next hop column, and its label in the copied text. |
| `web.text.route_weight` | String | `Weight` | Header of the route table's weight column, and its label in the copied text. |
| `web.text.route_local_preference` | String | `Local Preference` | Header of the route table's local preference column, and its label in the copied text. |
| `web.text.route_med` | String | `MED` | Header of the route table's MED column, and its label in the copied text. |
| `web.text.route_communities` | String | `Communities` | Header of the route table's communities column, and its label in the copied text. |
| `web.text.route_ext_communities` | String | `Extended Communities` | Header of the route table's extended communities column, and its label in the copied text. |
| `web.text.route_originator` | String | `Originator` | Header of the route table's originator column, and its label in the copied text. |
| `web.text.route_peer` | String | `Peer` | Header of the route table's peer column, and its label in the copied text. |
| `web.text.route_age` | String | `Age` | Header of the route table's age column, and its label in the copied text. |
| `web.text.traceroute_hop` | String | `Hop` | Header of the traceroute table's hop number column, also in the copied text. |
| `web.text.traceroute_ip_address` | String | `IP Address` | Header of the traceroute table's IP address column, also in the copied text. |
| `web.text.traceroute_hostname` | String | `Hostname` | Header of the traceroute table's hostname column, also in the copied text. |
| `web.text.traceroute_asn` | String | `ASN` | Header of the traceroute table's ASN column, also in the copied text. |
| `web.text.traceroute_loss` | String | `Loss` | Header of the traceroute table's packet loss column, also in the copied text. |
| `web.text.traceroute_sent` | String | `Sent` | Header of the traceroute table's probe count column, also in the copied text. |
| `web.text.traceroute_last` | String | `Last` | Header of the traceroute table's last round-trip time column, also in the copied text. |
| `web.text.traceroute_avg` | String | `AVG` | Header of the traceroute table's average round-trip time column, also in the copied text. |
| `web.text.traceroute_best` | String | `Best` | Header of the traceroute table's best round-trip time column, also in the copied text. |
| `web.text.traceroute_worst` | String | `Worst` | Header of the traceroute table's worst round-trip time column, also in the copied text. |
| `web.text.traceroute_no_value` | String | `—` | Text in a traceroute table cell that has no value, also in the copied text. |
| `web.text.traceroute_no_rtt` | String | `*` | Text in a traceroute table cell of a round-trip time that is missing (a probe that timed out), also in the copied text. |
| `web.text.copied_routes` | String | `Routes For: {target}` | First line of a route result's copied text. `{target}` is the query target. |
| `web.text.copied_traceroute` | String | `Traceroute to {target} from {source}` | First line of a traceroute result's copied text. `{target}` is the traceroute's target and `{source}` its source. |
| `web.text.copied_timestamp` | String | `Timestamp: {timestamp} UTC` | Second line of a result's copied text. `{timestamp}` is the time of the result, in UTC. |
| `web.text.copied_active` | String | `active path` | State of the active route, in brackets after its prefix in the copied text. |
| `web.text.copied_filtered` | String | `filtered` | State of a filtered route, in brackets after its prefix in the copied text. |
| `web.text.copied_candidate` | String | `candidate` | State of any other route, in brackets after its prefix in the copied text. |
| `web.text.copied_error` | String | `An error occurred while parsing the output: '{error}'` | Copied in place of a result that can't be read. `{error}` is the error. |

#### Example: Complete Text Customization
```yaml title="config.yaml"
web:
  text:
    title_mode: "all"
    title: "Network Operations Center"
    subtitle: "AS65000 Looking Glass"

    # Customize form labels
    query_location: "Router Location"
    query_type: "Diagnostic Type"
    query_target: "Destination"

    # Customize "My IP" feature
    ip_button: "Detect My IP"
    ip_select: "Choose your IP address"

    # Customize hostname resolution
    fqdn_message: "We found these IP addresses for {fqdn}"
    fqdn_error: "Could not resolve hostname {fqdn}"

    # Customize status indicators
    cache_prefix: "Cached result expires in "
    rpki_valid: "✓ Valid ROA"
    rpki_invalid: "✗ Invalid ROA"
```

### Footer Links

Add custom links to the footer for documentation, policies, or external resources. The default is one PeeringDB link to `https://www.peeringdb.com/asn/{primary_asn}`. Setting `web.links` replaces the default.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.links[].title` | String | | Link text displayed to users. |
| `web.links[].url` | URL | | Destination URL. Can use `{primary_asn}` placeholder. |
| `web.links[].show_icon` | Boolean | `true` | Show external link icon. |
| `web.links[].side` | String | `left` | Footer side: `left` or `right`. |
| `web.links[].order` | Integer | `0` | Display order (lower numbers first). |

#### Example: Footer Links
```yaml title="config.yaml"
web:
  links:
    # Default PeeringDB link (uses primary_asn automatically)
    - title: "PeeringDB"
      url: "https://www.peeringdb.com/asn/{primary_asn}"
      side: "right"
      order: 1

    # Company website
    - title: "Our Website"
      url: "https://example.net"
      show_icon: false
      side: "left"
      order: 0

    # Network status page
    - title: "Network Status"
      url: "https://status.example.net"
      side: "right"
      order: 2
```

### Footer Menus

Add dropdown menus in the footer for longer content like terms of service or help documentation. The defaults are a `Terms` menu and a `Help` menu. Setting `web.menus` replaces the defaults.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.menus[].title` | String | | Menu title shown to users. |
| `web.menus[].content` | String | | Menu content (markdown supported) or path to file. |
| `web.menus[].side` | String | `left` | Footer side: `left` or `right`. |
| `web.menus[].order` | Integer | `0` | Display order (lower numbers first). |

!!! info

    For the `content` field, you can either provide the content directly in YAML (for short text) or specify a path to a markdown file (for longer content). If the value is shorter than 260 characters and names an existing file, Hyperglass loads the file. Content can use `{site_title}`, `{org_name}` and `{version}`.

#### Example: Footer Menus
```yaml title="config.yaml"
web:
  menus:
    # Load terms from external file
    - title: "Terms of Service"
      content: "/etc/hyperglass/legal/terms.md"
      side: "left"
      order: 0

    # Inline help content
    - title: "Help"
      content: |
        ## How to use this looking glass

        1. Select a router location
        2. Choose your query type (ping, traceroute, etc.)
        3. Enter an IP address or hostname
        4. Click Submit

        For technical support, email network@example.com
      side: "right"
      order: 0
```

### Theme Customization

Customize colors, fonts, and appearance of the web interface.

#### Colors

You can customize both functional and palette colors:

**Palette Colors:**
```yaml title="config.yaml"
web:
  theme:
    colors:
      # Basic colors
      black: "#000000"
      white: "#ffffff"
      dark: "#010101"
      light: "#f5f6f7"
      gray: "#c1c7cc"
      filtered: "#c1c7cc"

      # Brand colors
      red: "#d84b4b"
      orange: "#ff6b35"
      yellow: "#edae49"
      green: "#35b246"
      blue: "#314cb6"
      teal: "#35b299"
      cyan: "#118ab2"
      pink: "#f2607d"
      purple: "#8d30b5"
```

**Functional Colors:**

Each unset functional color takes the value of a palette color: `primary` from `cyan`, `secondary` from `blue`, `success` from `green`, `warning` from `yellow`, `error` from `orange` and `danger` from `red`. The example shows the defaults.

```yaml title="config.yaml"
web:
  theme:
    colors:
      # Main brand colors
      primary: "#118ab2"    # Main interactive elements
      secondary: "#314cb6"  # Secondary elements

      # Status colors
      success: "#35b246"    # Success states
      warning: "#edae49"    # Warning states
      error: "#ff6b35"      # Error states
      danger: "#d84b4b"     # Danger states
```

#### Fonts

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.theme.fonts.body` | String | `Nunito` | Font family for body text. |
| `web.theme.fonts.mono` | String | `Fira Code` | Font family for monospace text (IPs, commands, etc.). |
| `web.theme.fonts.download` | Boolean | `false` | Download non-default fonts from Google Fonts when the UI is built. The default fonts ship with hyperglass. |

#### Default Color Mode

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.theme.default_color_mode` | String | | Default theme: `light` or `dark`. If not set, uses system preference. |

#### Example: Complete Theme Customization
```yaml title="config.yaml"
web:
  theme:
    default_color_mode: "dark"

    colors:
      # Corporate brand colors
      primary: "#1e3a8a"      # Corporate blue
      secondary: "#059669"     # Corporate green

      # Custom palette
      blue: "#1e40af"
      green: "#047857"
      red: "#dc2626"

    fonts:
      body: "Inter"           # Modern sans-serif
      mono: "JetBrains Mono"  # Developer-friendly monospace
```

### Output Highlighting

Highlight specific patterns in query results for better visibility.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.highlight[].pattern` | String | | Required. Regular expression pattern to match. Use single quotes in YAML, so backslashes stay literal. |
| `web.highlight[].label` | String | | Optional label for the highlight rule. |
| `web.highlight[].color` | String | `primary` | Name of a `web.theme.colors` key, for example `primary`, `warning` or `blue`. |

#### Example: Output Highlighting
```yaml title="config.yaml"
web:
  highlight:
    # Highlight your own ASN in BGP paths
    - pattern: "65000"
      label: "Our ASN"
      color: "primary"

    # Highlight private IP ranges
    - pattern: '192\.168\.\d+\.\d+'
      label: "RFC 1918"
      color: "warning"

    # Highlight packet loss
    - pattern: '\d+% loss'
      label: "Packet Loss"
      color: "error"
```

### Developer Credit

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `web.credit.enable` | Boolean | `true` | Show the Hyperglass credit in the footer. |

!!! info

    **Note from the Developer**

    If your organization's policy allows, please consider keeping the developer credit enabled. The goal of this project is to get more networks using looking glasses to make all our lives easier. Since it's primarily other network operators who will use your looking glass, it helps them know where they can get their own.

---

## Complete Example Configuration

This example sets every key that `config.yaml` accepts, with a comment that explains each feature and its default. It ships as `.samples/sample_config.yaml`. Copy it to `/etc/hyperglass/config.yaml`, then remove or change what you do not need.

```yaml title="config.yaml"
--8<-- ".samples/sample_config.yaml"
```

---

## Next Steps

[**Configure Devices** - Set up routers and network devices](../configure/devices/index.md){ .md-button }

[**Configure Directives** - Define available query types](../configure/directives/index.md){ .md-button }

[**See Examples** - View real-world configuration examples](../configure/config/index.md#basic-configuration){ .md-button }
