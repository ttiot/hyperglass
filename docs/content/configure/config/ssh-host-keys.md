By default, Hyperglass logs in to whatever answers at a device's address. A machine that takes that address, or sits between the two, can read the password. With `ssh_host_keys`, Hyperglass checks the SSH host key of each device and [SSH proxy](../devices/ssh-proxy.md) before it sends the login.

| Parameter | Type | Default | Description |
| :-------- | :--- | :------ | :---------- |
| `ssh_host_keys.mode` | String | `ignore` | `ignore`, `accept_new` or `strict`. |
| `ssh_host_keys.file` | String | `known_hosts` in the application directory | OpenSSH known hosts file. A relative path starts from the application directory. |

| Mode | Host missing from the file | Key different from the file |
| :--- | :------------------------- | :-------------------------- |
| `ignore` | Accepted | Accepted. The file is not read. |
| `accept_new` | Accepted, and its key is added to the file | Refused |
| `strict` | Refused | Refused |

`accept_new` trusts the first machine that answers, and protects every session after that. `strict` also protects the first one, if you check the keys you put in the file.

```yaml title="config.yaml"
ssh_host_keys:
  mode: strict
  file: known_hosts
```

## Fill the File

The file has the format of OpenSSH's `~/.ssh/known_hosts`, so `ssh-keyscan` can write it. Run it from a network you trust, and compare the fingerprints with those the devices show on their console:

```shell
ssh-keyscan 192.0.2.1 router1.example.com >> /etc/hyperglass/known_hosts
ssh-keyscan -p 2222 192.0.2.2 >> /etc/hyperglass/known_hosts
ssh-keygen -lf /etc/hyperglass/known_hosts
```

For a device behind a proxy, run `ssh-keyscan` on the proxy, and add the proxy's own key as well.

- Name each host exactly as `address` does in `devices.yaml`: a device configured by hostname needs an entry for that hostname, not for its IP address. A port other than 22 is written `[192.0.2.2]:2222`, as `ssh-keyscan -p` does.
- Hashed names and `@revoked` lines work. Wildcards and `@cert-authority` lines do not.
- A host can have several keys, and any of them is accepted. If two devices behind different proxies use the same private address, add both keys under that address by hand, because `accept_new` refuses the second one.
- Hyperglass reads the file for each session, so an edit applies without a restart.
- `accept_new` must be able to write to the file. If it can't, new hosts are refused. In Docker, keep the file on a volume, or the keys are lost with the container.

## When a Key Is Refused

The query fails with [`messages.connection_error`](messages.md), and Hyperglass sends no login. The log gives the host, the fingerprint it presented and the path of the file.

If the device was replaced or its keys were regenerated, check the new fingerprint on its console, then replace the entry:

```shell
ssh-keygen -R 192.0.2.1 -f /etc/hyperglass/known_hosts
ssh-keyscan 192.0.2.1 >> /etc/hyperglass/known_hosts
```

Telnet has no host keys and HTTP devices do not use SSH, so this setting does not affect them. The connection tests of `hyperglass onboard` follow it.
