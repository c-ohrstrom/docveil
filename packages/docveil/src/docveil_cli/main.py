"""Entry point for the ``docveil`` command."""

from typing import Annotated

import typer
from rich.console import Console

import docveil_cli
import docveil_core
import docveil_llm

app = typer.Typer(
    name="docveil",
    help="Find and replace identifying information in documents, locally by default.",
    no_args_is_help=True,
)
console = Console()


def _version_callback(value: bool) -> None:
    if value:
        console.print(f"docveil {docveil_cli.__version__}")
        console.print(f"docveil-core {docveil_core.__version__}")
        console.print(f"docveil-llm {docveil_llm.__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_version_callback,
            is_eager=True,
            help="Show package versions and exit.",
        ),
    ] = False,
) -> None:
    """Find and replace identifying information in documents."""


@app.command()
def doctor() -> None:
    """Show provider, runtime and model status (not implemented yet)."""
    console.print("docveil doctor: not implemented yet (roadmap M3).")
