Each device must be configured with credentials that Hyperglass can use to log into the device and execute commands.

## Credential Configuration

| Parameter             | Type   | Default Value | Description                                            |
| :-------------------- | :----- | :------------ | :----------------------------------------------------- |
| `credential.username` | String |               | Username to use for authentication to the device.      |
| `credential.password` | String |               | Password to use for authentication to the device. With `key`, the passphrase that decrypts the key. |
| `credential.password_file` | String |          | Path to a file that holds the password, instead of `password`. The file must exist. See [Password file](#password-file). |
| `credential.key`      | String |               | Path to SSH private key used for authentication to the device. The file must exist. |

Set `password` or `password_file`, `key`, or a key with one of the two. Hyperglass rejects a credential that has neither a password nor a key, and one that sets both `password` and `password_file`. Any other key under `credential` is ignored, and Hyperglass logs a warning at startup that names the device and the key. A device key such as `port` belongs next to `address`, not under `credential`.

### Examples

#### Username & Password

```yaml title="devices.yaml" hl_lines="5 6 7"
devices:
    - name: New York, NY
      address: 192.0.2.1
      platform: cisco_ios
      credential:
          username: you
          password: your password
      attrs:
          source4: 192.0.2.1
          source6: "2001:db8::1"
```

#### SSH Private Key

```yaml title="devices.yaml" hl_lines="5 6 7"
devices:
    - name: San Francisco, CA
      address: 192.0.2.2
      platform: juniper
      credential:
          username: you
          key: /path/to/your/ssh/key
      attrs:
          source4: 192.0.2.2
          source6: "2001:db8::2"
```

#### Password file

```yaml title="devices.yaml" hl_lines="5 6 7"
devices:
    - name: Chicago, IL
      address: 192.0.2.3
      platform: cisco_ios
      credential:
          username: you
          password_file: /run/secrets/chicago-password
      attrs:
          source4: 192.0.2.3
          source6: "2001:db8::3"
```

## Password file

`password_file` keeps the password out of `devices.yaml`. Use it with a secret that your platform writes to a file, such as a Docker or Kubernetes secret, or a Nomad `template` that reads from Vault.

- Hyperglass reads the file each time it connects to the device, so a rotated password applies to the next query without a restart.
- Hyperglass stores the path, not the password, in its Redis state. A `password` written in `devices.yaml` is stored there in clear text.
- One trailing line ending is removed. Any other whitespace is part of the password.
- The file must exist when Hyperglass starts, and the user that runs Hyperglass must be able to read it. In a container, that is UID `10001`.
- With `key`, the file holds the passphrase that decrypts the key.

If the file is missing, unreadable, empty or not UTF-8 text when a query runs, the query fails with an authentication error. The log names the file and the username; the error shown to the visitor names neither.

The same setting applies to the credential of an [SSH proxy](ssh-proxy.md).
