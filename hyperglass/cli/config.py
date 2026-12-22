"""Check the configuration files from the command line."""

# Third Party
import typer

config = typer.Typer(help="Check the configuration files", no_args_is_help=True)


@config.callback()
def _config() -> None:
    """Check the configuration files."""


@config.command(name="check")
def _check(
    strict: bool = typer.Option(False, "--strict", help="Also fail on warnings"),
) -> None:
    """Validate the configuration files without starting Hyperglass."""
    # Project
    from hyperglass.log import log
    from hyperglass.settings import Settings
    from hyperglass.configuration.check import check_config

    # The report below replaces what validation logs, which would repeat each issue.
    log.remove()
    result = check_config()

    # Plain lines on stdout, so names are never read as markup and lines can be filtered.
    for issue in result.issues:
        typer.echo(str(issue))

    errors, warnings = result.count("error"), result.count("warning")
    valid = not (errors or (strict and warnings))
    typer.secho(
        f"{Settings.app_path}: {'valid' if valid else 'not valid'}, "
        f"{result.devices} devices, {result.directives} custom directives, "
        f"{errors} errors, {warnings} warnings",
        fg="green" if valid else "red",
    )
    if not valid:
        raise typer.Exit(1)
