Once you have a basic configuration working, you can customise the Hyperglass interface, query policy, messages, and device behaviour from the configuration files.

## Configuration Files

| File Name    |                         Docs                          | Purpose                                                                    |
| :----------- | :---------------------------------------------------: | :------------------------------------------------------------------------- |
| `config`     |     [Config File Docs](config/index.md)     | Application-wide configuration such as logging, web UI customization, etc. |
| `devices`    |    [Devices File Docs](devices/index.md)    | Your devices and their associated configurations.                          |
| `directives` | [Directives File Docs](directives/index.md) | Custom directives (commands).                                              |

!!! info

    **File Extensions**
    All the examples in the docs are provided in [YAML](https://yaml.org/) format, but [TOML](https://toml.io/), JSON, and Python files are also supported.

### Check the Files

`hyperglass config check` validates the files in `HYPERGLASS_APP_PATH` without starting Hyperglass. It does not need Redis or the devices to be reachable, and it changes nothing, so you can run it next to a running instance before you restart it, or in a deployment pipeline.

```shell
$ hyperglass config check
error: config.yaml: cache.tiemout: Extra inputs are not permitted
error: devices.yaml: New York: Platform 'ciscoo' is not supported. Did you mean 'cisco_xr'?
warning: devices.yaml: London: Device names a directive that does not exist. Did you mean 'my-ping'? (directive=my-pign)
/etc/hyperglass: not valid, 1 devices, 1 custom directives, 2 errors, 1 warnings
```

Starting Hyperglass stops at the first error. The check goes on after one, so a single run reports the errors of each file, device and directive. An error stops Hyperglass from starting. A warning does not, but something will not work as written: a key that is ignored, a directive or plugin that does not exist, an address that does not resolve, or a key or password file that the user running the check cannot read.

The exit code is `0` when there is no error, and `1` otherwise. With `--strict`, warnings also return `1`.

The output never contains passwords, and a YAML syntax error is reported by its line and column only. The check runs the code of configured [plugins](../extend/plugins.md) and Python configuration files, as starting Hyperglass does. It does not log in to devices: use [`hyperglass onboard test`](devices/onboarding.md) for that.

### Using a Python File

When using a Python file for an Hyperglass configuration, use one of the following methods:

#### Define a Function Named `main`

```python title="Example: Using a Python function to define configuration parameters"
def main():
  return {
    "org_name": "Your Organization Name",
    "web": {
      "theme": {
        "colors": {
          "blue": "#0000ff",
        }
      }
    }
  }

# The main function can also be an async function.
async def main():
  config = await some_function_to_fetch_config()
  return config
```

#### Define a Dictionary Named `main`

```python title="Example: Using a Python dictionary to define configuration parameters"
main = {
    "org_name": "Your Organization Name",
    "web": {
      "theme": {
        "colors": {
          "blue": "#0000ff",
        }
      }
    }
  }
```

## Built-in Directives

Hyperglass ships with predefined [directives](directives/index.md) for the following [platforms](../reference/platforms.md):

--8<-- "docs/snippets/platforms-list.md"

Most built-in ping and traceroute directives set their source address from the following optional `attrs`. Without them, the commands run without the source option and the device selects the source address. See [device attributes](devices/index.md) for details and for the platforms and VRF forms that do not use them.

| Attribute | Value                                                     |
| :-------- | :-------------------------------------------------------- |
| `source4` | IPv4 address used to source Ping and Traceroute commands. |
| `source6` | IPv6 address used to source Ping and Traceroute commands. |

!!! warning

    Hyperglass does not start if a device is missing an attribute that a custom directive references.
