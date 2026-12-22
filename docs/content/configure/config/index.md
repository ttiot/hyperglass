---
title: Config file
description: Hyperglass config.yaml file reference
---

The `config.yaml` file is broken into multiple sections. For one file that sets every option, with a comment that explains each feature, see the [complete example configuration](../../reference/complete-config.md#complete-example-configuration). It also ships as `.samples/sample_config.yaml`.

## Defaults

Every feature and API endpoint follows two rules for its default:

- **On by default:** a feature that works without additional configuration and exposes nothing more.
- **Off by default:** a feature that needs additional configuration, such as credentials, API keys, external services or extra infrastructure, or that exposes more, such as more information, more attack surface, debug output, API documentation or wider target classes.

An API endpoint that only a feature that is off uses is not registered, and returns 404. `GET /api/myip` is the exception: it returns only the caller's own address, so it stays registered when `web.my_ip` is `off`. New options follow the same rules.

## Top Level Parameters

| Parameter          | Type            | Default Value                     | Description |
| :----------------- | :-------------- | :-------------------------------- | :---------- |
| `cors_origins`     | List of Strings |                                   | Allowed CORS hosts. By default, no CORS hosts are allowed. |
| `fake_output`      | Boolean         | false                             | Return static fake output, for development and testing. |
| `org_name`         | String          | Beloved Hyperglass User           | Your organization's name. |
| `plugins`          | List of Strings |                                   | File names of common Hyperglass [plugins](../../extend/plugins.md) to load from the `plugins` folder of the application directory. |
| `primary_asn`      | String          | 65001                             | Your organization's primary ASN. Used to set default UI text and the PeeringDB link. |
| `request_timeout`  | Number          | 90                                | Global timeout in seconds for all requests. |
| `max_targets`      | Number          | 10                                | Most targets one query can include for a directive with `multiple`. From 1 to 100. The form stops offering another target at this number, and a longer list is refused with [`messages.too_many_targets`](messages.md). |
| `max_device_sessions` | Number     | No limit                          | Most sessions open on one device at once. See [Device Session Limit](../../install/query-limit.md#device-session-limit). |
| `site_description` | String          | `{org_name}` Network Looking Glass | `<meta>` description. `{org_name}` is replaced with `org_name`. |
| `site_title`       | String          | Hyperglass                        | Browser title, also used in the API documentation title and the default terms & conditions. |

#### Example with Defaults

```yaml title="config.yaml"
cors_origins: []
fake_output: false
org_name: Beloved Hyperglass User
plugins: []
primary_asn: 65001
request_timeout: 90
max_targets: 10
site_description: "{org_name} Network Looking Glass"
site_title: Hyperglass
```

## Other Configuration Sections

| Parameter    | Docs                                                                   | Description                                                      |
| :----------- | :--------------------------------------------------------------------- | :--------------------------------------------------------------- |
| `cache`      | [Caching Docs](../../install/caching.md)                      | Customise how Hyperglass caches responses.                       |
| `docs`       | [API Docs](api-docs.md)                         | Customise the generated API documentation.                       |
| `logging`    | [Logging Docs](logging.md)                      | Customize file logging, syslog, webhooks, etc.                   |
| `metrics`    | [Monitoring Docs](../../install/monitoring.md)                | Expose Prometheus metrics.                                       |
| `messages`   | [Messages Docs](messages.md)                    | Customize messages shown to users.                               |
| `ssh_host_keys` | [SSH Host Keys Docs](ssh-host-keys.md) | Check the identity of devices and SSH proxies before logging in. |
| `structured` | [Structured Output Docs](structured-output.md) | Customise how Hyperglass handles structured output from devices. |
| `web`        | [Web UI Docs](web-ui.md)                        | Customise the look and feel of Hyperglass's web UI.              |

## Caveats

### Arista EOS

The tested Arista EOS release does not supply certain route details in JSON output for `show ip bgp regex <pattern>` or `show ip bgp community <community>`. The timestamp and attached communities are absent, so Hyperglass uses the current time and an empty community list for those responses.

## Basic Configuration

To get started, Hyperglass only needs to know about your devices.

!!! info

    **Devices** are your routers, switches, or whatever else you want to call the endpoints Hyperglass will query for information.

### Simple Device Configuration

```yaml title="devices.yaml"
devices:
    - name: NYC Router 1
      address: <IP address Hyperglass will use to log into the router>
      credential:
          username: <Username Hyperglass will use to log into the router>
          password: <Password Hyperglass will use to log into the router>
      platform: cisco_ios
      attrs:
          source4: <IPv4 address from which to source ping & traceroute commands>
          source6: <IPv6 address from which to source ping & traceroute commands>
```

For BGP community queries on Cisco IOS, the router may also need `ip bgp-community new-format`. See [Cisco IOS BGP communities](../../reference/platforms.md#cisco-ios-bgp-communities).

That's it!
