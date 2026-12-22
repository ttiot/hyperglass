## What is a directive?

!!! tip

    A **directive** is a defined configuration for one or more **commands** to run on a device. For example, a BGP Route query is a built-in directive. A directive defines:

    -   What command (or commands) to run on the device
    -   Type of UI field, text input or select
    -   If the field can accept multiple values
    -   Help information to show about the directive
    -   Validation rules

Each directive has the following options:

| Parameter            | Type            | Default Value | Description                                                                                                                                                                |
| :------------------- | :-------------- | :------------ | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `name`               | String          |               | Display name of the directive.                                                                                                                                             |
| `rules`              | List of Rules   | One rule with no validation | List of [rule configs](#rules)                                                                                                                                             |
| `field`              | Mapping         |               | Required. Mapping/dict of [fields config](#fields). Set `null` for a directive without an input field.                                                                    |
| `info`               | String          |               | File path to markdown-formatted help information about the directive. The file must exist.                                                                                 |
| `plugins`            | List of Strings |               | File names of [plugins](../../extend/plugins.md) to use with this directive. The files must be in the `plugins` folder of the Hyperglass app directory. The extension is optional. A missing file is logged as a warning and does not run. |
| `groups`             | List of Strings |               | List of names by which directives are grouped in the UI.                                                                                                                   |
| `multiple`           | Boolean         | `false`       | Command supports receiving multiple values. For example, Cisco IOS's `show ip bgp community` accepts multiple communities as arguments. See [several targets](#several-targets). |
| `multiple_separator` | String          | `" "`         | String by which multiple values are separated. For example, a list of values `[65001, 65002, 65003]` would be rendered as `65001 65002 65003` for when the command is run. |
| `variables`          | Mapping         |               | Mapping/dict of [optional variables](#variables): a fixed list of values, a whole number in a range, or text that matches a pattern.                                                                                |
| `retain`             | Boolean         | `true`        | Let browsers keep this directive's results in [query history](../config/web-ui.md#query-history), and visitors copy them into [share snapshots](../config/share.md). Set `false` to [keep them out](#keep-results-out-of-history). |

## Several targets

With `multiple: true`, a visitor can submit several targets in one query. A text field shows one input per target, with a button to add another (`web.text.add_target`) and a button on each to remove it (`web.text.remove_target`); a select field lets the visitor select several options. The device runs the rule's command once, with the targets joined by `multiple_separator` in place of `{target}`.

Each target is validated on its own against the [rules](#rules), with the same checks as a single target, and every target must match the same rule, because one command runs for all of them. A query whose targets match different rules, such as an IPv4 and an IPv6 address under separate IPv4 and IPv6 rules, is refused; submit them as separate queries. The results, the cache and query history use the full list of targets.

Without `multiple: true`, a query takes one target, and a longer list is refused. A target can have at most 1024 characters.

When several locations are selected, a query type takes several targets only if its directive has `multiple: true` on every selected location. Otherwise the form takes one target, and keeps only the first when a location is added.

A query can include at most [`max_targets`](../config/index.md#top-level-parameters) targets (default 10). The form stops offering another input, another selected option, or another target from a link at that number, and the backend refuses a longer list with `messages.too_many_targets`.

On a shell platform a bare `{target}` is quoted as one argument, so the joined list stays one argument (`ping '192.0.2.1 192.0.2.2'`). Put `{target}` inside a quoted word, as in `vtysh -c "show bgp community {target}"`, when the command should see the targets as separate words.

```yaml title="directives.yaml"
bgp-community-several:
    name: BGP Communities
    multiple: true
    multiple_separator: " "
    rules:
        - condition: '^[0-9]+:[0-9]+$'
          command: "show ip bgp community {target}"
    field:
        description: "Communities"
```

A [link to a filled-in form](../../use/user-guide.md#link-to-a-filled-in-form) fills several targets when it repeats `target`.

## Rules

A rule is a way of saying "if a query target matches the rule's conditions, run this command".

!!! warning

    Custom directives shell-quote complete arguments after substituting targets, device attributes and selected variables on Linux, BIRD, FRR, OpenBGPD, SONiC, ArcOS, Cumulus Linux, VyOS, TNSR and the other Netmiko device types that log in to a Linux shell or VyOS operational mode (`cisco_apic`, `corelight_linux`, `edgecore_sonic`, `f5_linux`, `ovs_linux`, `opengear_linux`, `zpe_nodegrid`, `brocade_vyos`, `vyatta_vyos` and `ubiquiti_edgerouter`). Supported `_ssh` aliases receive the same protection. Built-in directives on these platforms use the same quoting. Quoted placeholders remain within their original argument. Trusted template pipelines and redirections remain operators; visitor input cannot add operators. Malformed quotes and arguments containing line breaks or NUL fail before execution.

    Templates support literal command words, quoted arguments, pipelines and redirections. Shell expansions in template words become literal text. Here-documents are rejected because their bodies do not use argument quoting. Do not pass placeholders to `eval`, `sh -c` or another interpreter that executes its arguments as code. Quoting protects one shell parsing layer, not the router command language. Use IP rules or anchored allowlists to restrict which router operations visitors can request. Field validation alone is not a command-safety boundary.

| Parameter   | Type            | Default Value | Description                                                                                    |
| :---------- | :-------------- | :------------ | :--------------------------------------------------------------------------------------------- |
| `condition` | String          |               | IP prefix in which the target must be contained, or a regular expression the target must match. A malformed prefix, such as `10.0.0.1/16` with host bits set, stops startup. `null` matches every target. |
| `action`    | String          | permit        | `permit` or `deny` the directive target when this rule is matched.                             |
| `commands`  | List of Strings |               | Commands to run when this rule matches. `{target}` is replaced with the query target, and `{mask}` with its IPv4 netmask. Other placeholders are filled from device `attrs` or directive [variables](#variables). `command` is an alias for one command. |
| `vrf_command` | String | | Single command form used when the device has `vrf` set. Use `{vrf}` for the validated VRF name. |
| `vrf_commands` | List of Strings | | Multiple-command alternative to `vrf_command`. |
| `fallback_command` | String | | Command to run when the device rejects `command`, for older software. The device's error output is replaced by the fallback output, and a warning names the device. Applies to SSH devices. A device with `vrf` set runs the rule's `vrf_command` instead, when the rule has one, and then does not use fallbacks. |
| `fallback_commands` | List of Strings | | Multiple-command alternative to `fallback_command`, matched to `commands` by position. |
| `fallback_os_version` | String | | Version filter, such as `<16` or `>=12,<16`. A device whose `os_version` meets it runs the fallback commands directly, without trying `command` first. Only the leading dotted numbers of `os_version` are compared. |

### IP Rule

| Parameter           | Type    | Default Value | Description                                                                                                                                                                                                       |
| :------------------ | :------ | :------------ | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `ge`                | Number  | 0             | Minimum prefix length to match, inclusive.                                                                                                                                                                        |
| `le`                | Number  | 32,128        | `32` for IPv4 evaluations, `128` for IPv6 evaluations. Maximum prefix length to match, inclusive.                                                                                                                 |
| `allow_reserved`    | Boolean | `false`       | Allow reserved targets: IPv4 `240.0.0.0/4` and the IETF reserved IPv6 blocks, such as `::/8` and `100::/8`. RFC1918, documentation ([RFC5737](https://www.rfc-editor.org/rfc/rfc5737.html), `2001:db8::/32`) and benchmarking ranges are not reserved and pass. Use a `deny` rule to block them. |
| `allow_unspecified` | Boolean | `false`       | Allow unspecified targets (`0.0.0.0` `::`). A default route query such as `0.0.0.0/0` is not unspecified and passes. |
| `allow_loopback`    | Boolean | `false`       | Allow [loopback](https://www.rfc-editor.org/rfc/rfc1700.html) targets (`127.0.0.0/8` `::1`). |
| `allow_link_local`  | Boolean | `false`       | Allow link-local targets: IPv4 `169.254.0.0/16` and IPv6 `fe80::/10`. A prefix such as `fe80::/64` is link-local; `::/0` is not. An IPv6 zone, such as `fe80::1%eth0`, lets the visitor choose the router interface for the query. Zones are refused unless this option is set, and then only on a link-local host address: never on prefixes (`fe80::%eth0/64`) or other addresses (`2001:db8::1%eth0`). |

The `allow_*` options apply only through the IP rule that contains the target and accepts it. In a directive with IP rules, an IP address or prefix accepted by a pattern rule or a rule without validation, wherever that rule is in the list, is checked as if by an IP rule with every option off: zoned, loopback, unspecified, link-local and reserved targets are refused. To accept one of these, add an IP rule that contains it, with the matching option, before the other rule. A directive without IP rules does not check address classes.

Put IP rules first to get the class policy. When a pattern rule or a rule without validation comes before the IP rules, the check is best-effort: it applies only to values that parse as an IP address or prefix, so values such as `localhost`, `127.1`, `0x7f.0.0.1`, `2130706433`, `010.0.0.1` or `8.8.8.8 ::1` still pass, and some devices read them as addresses the policy would refuse.

#### Examples

##### Require IPv4 Queries between /8 and /24

```yaml title="directives.yaml" hl_lines="5 6"
your-directive:
    name: IP Route
    rules:
        - condition: 0.0.0.0/0
          ge: 8
          le: 24
          command: "show ip route {target} {mask}"
    field:
        description: IP address or prefix
```

Given a query target of 198.18.0.0/15, the command run on the device would be:

```none
show ip route 198.18.0.0/15 255.254.0.0
```

`{target}` keeps the prefix length. To send only the network address, rewrite the target with an [input plugin](../../extend/plugins.md#convert-a-cidr-prefix-to-network-and-mask).

##### Deny a Specific Prefix

```yaml title="directives.yaml" hl_lines="5"
your directive:
    name: BGP Route
    rules:
        - condition: "192.0.2.0/24"
          action: deny
        - condition: "0.0.0.0/0"
          command: "show ip bgp {target}"
    field:
        description: IP address or prefix
```

In this example, a query of any IP address or prefix contained within 192.0.2.0/24 will result in an error.

##### Run Multiple Commands

```yaml title="directives.yaml" hl_lines="6 7"
your-directive:
    name: BGP Communities
    rules:
        - condition: '^65000:[0-9]+$'
          commands:
              - "show route table inet.0 community {target} detail"
              - "show route table inet6.0 community {target} detail"
    field:
        description: BGP community
```

In this example, a query of `65000:1` would result in the following commands being sent to the device:

```none
show route table inet.0 community 65000:1 detail
show route table inet6.0 community 65000:1 detail
```

The output for both commands will be shown as the query result.

### Regex Validation

To validate input by regex pattern, specify a regex pattern as the `condition`. Matching is case-insensitive and starts at the beginning of the target. A `condition` of `*` matches any non-empty target.

```yaml title="directives.yaml"
your-directive:
    name: DNS Query
    rules:
        - condition: '^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.example\.net$'
          command: dig {target}
    field:
        description: Host name
```

### No Validation

```yaml title="directives.yaml" hl_lines="4"
your-directive:
    name: IP Route
    rules:
        - condition: null
          command: show ip route {target}
    field:
        description: IP address or prefix
```

This example disables target validation. Shell-backed platforms still quote substituted arguments, but the rule does not restrict router operations. Use a restrictive rule for public directives. On a shell-backed platform, a target of `example text` produces:

```none
show ip route 'example text'
```

## Fields

### Text Input

| Parameter     | Type   | Default Value | Description                                           |
| :------------ | :----- | :------------ | :---------------------------------------------------- |
| `description` | String |               | Field description, displayed as a label or help text. |
| `validation`  | String |               | Regex pattern to validate text input.                 |

### Select

| Parameter     | Type            | Default Value | Description                                           |
| :------------ | :-------------- | :------------ | :---------------------------------------------------- |
| `description` | String          |               | Field description, displayed as a label or help text. |
| `options`     | List of Options |               |                                                       |

#### Options

Each select option uses the following schema:

| Parameter     | Type   | Default Value | Description                                              |
| :------------ | :----- | :------------ | :------------------------------------------------------- |
| `description` | String |               | Field description, displayed as a label or help text.    |
| `name`        | String |               | If specified, will be used as the option's display name. |
| `value`       | String |               | Option value sent to the device.                         |

### Examples

Example of a text directive expecting a string value matching a regex pattern:

```yaml title="directives.yaml" hl_lines="6 7 8"
your-directive:
    name: IP Route
    rules:
        - condition: null
          command: show ip route {target}
    field:
        description: IP of target
        validation: '[0-9a-f\.\:]+'
```

Example of a select directive:

```yaml title="directives.yaml" hl_lines="6 7 8 9 10 11 12"
your-directive:
    name: BGP Community
    rules:
        - condition: null
          command: show ip bgp community {target}
    field:
        description: BGP community to show
        options:
            - value: "65001:1"
              description: Provider A Routes
            - value: "65001:2"
              description: Provider B Routes
```

## Variables

A directive can declare extra template variables next to `{target}`. Each variable appears in the UI as its own field. Hyperglass rejects a value the variable does not allow before it builds the command.

A variable takes its values from exactly one of `items`, `type` or `pattern`:

- `items`: a select field. The user picks one of the configured values.
- `type: int`: a text field for a whole number from `min` to `max`.
- `pattern`: a text field for one word that matches a regular expression.

| Parameter  | Type          | Default Value | Description                                                                              |
| :--------- | :------------ | :------------ | :--------------------------------------------------------------------------------------- |
| `name`     | String        | Variable key  | Field label in the UI.                                                                   |
| `description` | String     |               | What to type, shown in the empty field of a variable with `type` or `pattern`. Without it, a number shows its range. |
| `command`  | String        | `""`          | Text inserted before the selected value, for example `" group "`.                        |
| `required` | Boolean       | `false`       | If `false`, the variable can stay empty, and its placeholder renders as an empty string. |
| `items`    | List of Items |               | Allowed values, at least one. Each item has `name`, `value` and `description`. `value` defaults to `name`. |
| `type`     | String        |               | `int`: the value is a whole number, written in ASCII digits without leading zeros or `-0`. |
| `min`      | Integer       | `0`           | With `type: int`, the smallest number allowed. Set a negative `min` to allow negative numbers. |
| `max`      | Integer       |               | With `type: int`, the largest number allowed. Without it, there is no upper limit.       |
| `pattern`  | String        |               | A [Python regular expression](https://docs.python.org/3/library/re.html#regular-expression-syntax) that the whole value must match. |
| `max_length` | Integer     | `64`          | With `pattern`, the longest value allowed, up to 255 characters.                         |

Variable keys must be valid identifiers and cannot be `target` or `mask`. A variable placeholder needs no matching device `attrs` entry. On shell-backed platforms, Hyperglass expands the configured command prefix first, then substitutes and shell-quotes the selected value within its complete argument.

```yaml title="directives.yaml" hl_lines="7 8 9 10 11 12 13 14 15 16 17 18"
show-bgp-summary:
    name: BGP Summary
    rules:
        - condition: null
          command: show bgp summary{instance}{group}
    field: null
    variables:
        instance:
            name: Routing Instance
            command: " instance "
            items:
                - name: Internet
                  value: inet
        group:
            name: BGP Group
            command: " group "
            items:
                - name: party_x
```

With no selection, the command is `show bgp summary`. With both selected, the command is `show bgp summary instance inet group party_x`. The API accepts the selection as `queryVariables`, for example `{"queryVariables": {"group": "party_x"}}`.

Set `required: true` to reject queries without a value. Hyperglass rejects unknown variable keys and values the variable does not allow. Variable selections form part of the query cache key, so different selections do not share cached results.

### Typed values

A number or a pattern lets the user type a value instead of picking one. This directive checks a TCP port, with the port as its own argument:

```yaml title="directives.yaml" hl_lines="8 9 10 11 12 13 14 15"
tcp-port:
    name: TCP Port Check
    rules:
        - condition: 0.0.0.0/0
          command: nc -w 3 -z -v {target}{port}
    field:
        description: IP address
    variables:
        port:
            name: Port
            command: " "
            type: int
            min: 1
            max: 65535
            required: true
```

With the target `192.0.2.1` and the port `443`, the command is `nc -w 3 -z -v 192.0.2.1 443`. The API accepts the value as a string: `{"queryVariables": {"port": "443"}}`.

A value matched by a `pattern` is always one word, whatever the pattern allows:

- It cannot contain whitespace or control characters, so it cannot add an argument.
- On platforms without a shell, Hyperglass inserts the value as it is, without quoting. There, it also cannot contain ``; | & < > $ ` \ " ' ( ) [ ] { }``, which separate, redirect, substitute or quote on some device command lines. On shell-backed platforms the value is quoted, so these characters are literal.
- It cannot start with `-`, so the command does not read it as an option.
- It is at most `max_length` characters long, 64 by default.

The pattern is yours to keep narrow. A character such as `?` still has a meaning on some device command lines, so allow only the characters the value needs, for example `eth[0-9]{1,2}` for an interface name. Hyperglass does not send the pattern to the browser; it validates the value on the server. Set `description` to tell the user what to type.

!!! warning "Avoid nested repeats in a pattern"
    Hyperglass runs the pattern on text any visitor can send. A repeat inside a repeat, such as `([a-z0-9]+[-.]?)+`, can take so long on a value that almost matches that Hyperglass stops answering all requests. Use one repeat over a set of characters instead, such as `[a-z0-9.-]+`, and keep `max_length` low.


## Keep results out of history

By default, each browser keeps the results of its successful queries in its [query history](../config/web-ui.md#query-history). Set `retain: false` on a directive whose output should not be kept in the browser, for example because it is sensitive or large:

```yaml title="directives.yaml" hl_lines="12"
neighbor-entry:
    name: Neighbor Entry
    rules:
        - condition: 0.0.0.0/0
          ge: 32
          command: show ip arp {target}
        - condition: ::/0
          ge: 128
          command: show ipv6 neighbors {target}
    field:
        description: IP address
    retain: false
```

-   Results of the directive are shown as usual, but are not saved to the history. Nothing in the UI mentions it: no hint, icon or disabled button.
-   A query of several locations runs each location's own directive of the same name, as a query type with built-in directives of different vendors does. Only the locations whose directive retains its results are saved; when none does, the query is not saved at all.
-   Results saved before the directive was set to `retain: false` are deleted from each browser's history when the browser next shows the query form. A query left without results is removed.
-   With [share snapshots](../config/share.md) enabled, the directive's results can't be shared (HTTP 403), and snapshots made before it was set to `retain: false` are no longer served (HTTP 404). They are kept until they expire, so setting `retain: true` again serves them; delete them with `hyperglass share delete` or `hyperglass share clear`.
-   Built-in directives always retain their results. To keep a built-in query type out of history, [disable that built-in](../devices/index.md#examples) on the device and add a directive of your own with `retain: false`.
