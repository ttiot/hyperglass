## Portal

A portal is a Hyperglass instance that also queries other instances, its members. Visitors choose the locations of every member on one page, and a second page shows the state of each member. Each member stays a complete, independent instance: it keeps its own page, devices, credentials, rules and limits.

A member registers itself. Give it the portal's address and the shared token, and its locations appear on the portal.

### Set up the portal

```yaml title="config.yaml"
members:
    enable: true
    token_file: /etc/hyperglass/portal-token
```

A portal can have devices of its own. With `members.enable`, `devices.yaml` is optional.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `members.enable` | Boolean | `false` | Accept members, and show their locations. |
| `members.token` | String | | Secret the portal and its members share, at least 16 characters. |
| `members.token_file` | String | | File to read the token from, instead of `token`. It is read at each use. |
| `members.approval` | String | `auto` | `auto` makes a member available when it registers. With `manual`, an administrator first approves it. |
| `members.keepalive` | Duration | `30s` | Time between two signs of life of a member, from 5 seconds to 1 hour. The portal tells its members. |
| `members.down_after` | Integer | `3` | Missed signs of life after which a member is down. At least 2. |
| `members.remove_after` | Duration | `7d` | Time a member stays down before it is removed. At least 1 minute. |
| `members.lookup` | String | `BGP Route` | Name of the query type that asks every member for a route. `null` hides the [search](#ask-every-member). |
| `members.latency` | String | `Ping` | Name of the query type that measures the [latency between members](#latency-between-members). `null` hides it. |
| `members.webhook` | Mapping | | Where to send the [events](#events), with the same settings as [`logging.http`](logging.md). |
| `members.database` | String | `members.db` in the app directory | SQLite file with the registered members. Keep it on a volume. |
| `members.verify_ssl` | Boolean | `true` | Verify the members' certificates. |
| `members.ca_cert` | String | | CA certificate to trust for the members, as well as the system's. |

A duration is a number of seconds, or a number with a unit: `30s`, `15m`, `12h`, `7d` or `2w`.

### Set up a member

```yaml title="config.yaml"
portal:
    url: https://portal.example.com
    token_file: /etc/hyperglass/portal-token
    address: https://lg-paris.example.com
```

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `portal.url` | String | | The portal's address. |
| `portal.token` | String | | The portal's token. |
| `portal.token_file` | String | | File to read the token from, instead of `token`. |
| `portal.address` | String | | This instance's address, as the portal reaches it. Without it, the portal uses the address the registration comes from and this instance's port, over HTTP. Set it when the member is behind a proxy, NAT or a container network. |
| `portal.name` | String | `site_title` | Name the portal shows. |
| `portal.id` | String | From the name | Identifies the member on the portal: lower-case letters, digits and `-`. |
| `portal.description` | String | | Text the portal shows with the member. |
| `portal.maintenance` | String | | While set, the portal shows this message and sends no query to the member. |
| `portal.reference` | String | The first with the query type | Name or ID of the device the portal queries when it [asks every member](#ask-every-member). |
| `portal.prefixes` | List | | Prefixes this network holds. The portal [suggests](#suggested-network) this member for their addresses. |
| `portal.probe` | String | | Address of this network that answers pings, for the [latency between members](#latency-between-members). |
| `portal.key_file` | String | `portal.key` in the app directory | File with the key that proves the member's identity, created at the first start. Keep it on a volume. |
| `portal.verify_ssl` | Boolean | `true` | Verify the portal's certificate. |
| `portal.ca_cert` | String | | CA certificate to trust for the portal, as well as the system's. |

The portal sends the visitor's address in `X-Forwarded-For`. Add the portal to the member's `web.client_ip.trusted_proxies`; otherwise the member counts every query from the portal as one client in its `query_limit`.

### States of a member

| State | Meaning |
| :---- | :------ |
| Available | It gives signs of life, and the portal reaches it. |
| Maintenance | It has set `portal.maintenance`. |
| Unreachable | It gives signs of life, but the portal can't reach it. Check `portal.address` and the firewall. |
| Down | It missed `down_after` signs of life. |
| Pending | It waits for approval. Visitors don't see it. |
| Blocked | An administrator blocked it. Visitors don't see it. |

The locations of a member that is not available stay on the page but can't be selected. A member that comes back is available again at once. The time a portal was stopped doesn't count as an outage of its members.

### Manage the members

Run these commands on the portal:

| Command | Description |
| :------ | :---------- |
| `hyperglass members list` | List the members, with their state and last error. |
| `hyperglass members events` | List what happened to the members. |
| `hyperglass members approve <id>` | Let in a member that waits for approval. |
| `hyperglass members remove <id>` | Forget a member and its key. One that still runs registers again. |
| `hyperglass members block <id>` | Refuse a member, even if it registers again. |
| `hyperglass members unblock <id>` | Accept it again. |

A member that lost its key file is refused, because its id belongs to the old key. Remove it from the portal, and it registers again.

### Security

- The token lets an instance register and read what a member offers: names of locations and query types, `portal.prefixes` and `portal.probe`, never the devices' addresses or credentials. Visitors can read the prefixes and the probe address. Use HTTPS so it isn't sent in clear text.
- Anyone who can use the portal can query its members through it. The members' rules still apply.
- The database and the key file are created readable by their owner only.

### Ask every member

"Which networks see this address?", above the form, takes an address, a prefix or a hostname. It runs the `members.lookup` query type on one device of each available member: the one `portal.reference` names, or else the member's first with that query type.

When a query for one target runs on several locations and at least one answers with a [table of routes](../../reference/complete-config.md#structured-output-configuration), a comparison above the results shows the route each location uses: the most specific of its active routes. A location with only a default route is not counted as having one, and one that could not answer shows its message. The link button copies the query with all its locations; opening it fills in the form, and the results are then queried again.

### Suggested network

As a visitor types an address in the search, the portal names the member that declares the most specific `portal.prefixes` it is in, and can query only that member. No device is queried for this.

Above the comparison, the portal suggests the network the address most likely belongs to, and says why. The first rule that leaves a single network decides:

1. It declares the most specific prefix with the address.
2. It is the only one with a route.
3. It originates the route: the AS path is empty, or the origin is its `primary_asn`.
4. Its route is the most specific.
5. Its AS path is the shortest.

When two networks are as likely, nothing is suggested. The comparison also warns when the routes differ in prefix, origin or RPKI state. Both need [tables of routes](../../reference/complete-config.md#structured-output-configuration): text output can't be compared.

### Latency between members

On the members page, "Measure" runs the `members.latency` query type from each member to the `portal.probe` address of the others, one query at a time on a device. The times are the averages the devices report. Nothing is measured until a visitor asks, and each query counts in the `query_limit`. The member's rules must allow the addresses.

### Events

The members page lists the latest registrations, outages, returns, removals and maintenances. `hyperglass members events` shows them with details, such as the error, and with the decisions of administrators. The portal keeps the last 1000.

```yaml title="config.yaml"
members:
    webhook:
        provider: slack
        host: https://hooks.example.com/services/portal
```

`provider` is `slack`, `msteams` or `generic`. The portal sends each event at its next check, at most `keepalive` later. It tries again for a day when the webhook fails.

### Limits

- A member's result can't be [shared](share.md) from the portal.
- Members must run Hyperglass 3 with this feature.

### Metrics

With [`metrics`](../../install/monitoring.md) enabled, the portal reports `hyperglass_member_up`, `hyperglass_member_info`, `hyperglass_member_last_seen_seconds`, `hyperglass_member_queries_total` and `hyperglass_member_query_duration_seconds`.

### Texts

Change the page's title and labels with `web.text`, for example `members_title: Sites`.
