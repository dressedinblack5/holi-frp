"""Command-line entry point for holi-frp.

Usage: holi-frp start
"""

from __future__ import annotations

import argparse

from rich.console import Console

from holifrp import __version__
from holifrp.device import REGISTERED_SERIAL, DeviceProbe
from holifrp.registry import Registry
from holifrp.wizard import Wizard

console = Console(stderr=True)


def _styled_help(parser: argparse.ArgumentParser) -> None:
    """Print help with rich styling."""
    console.print()
    console.print(
        "[bold cyan]holi-frp[/bold cyan] — "
        "[italic]Owner-authorized Motorola bootloader-unlock / FRP recovery[/italic]"
    )
    console.print()
    console.print("[bold]Usage:[/bold]")
    console.print("  [green]holi-frp start[/green] [dim][--serial SERIAL] [--models PATH][/dim]")
    console.print()
    console.print("[bold]Commands:[/bold]")
    console.print("  [green]start[/green]        Run the guided FRP-recovery wizard")
    console.print("  [green]gui[/green]          Launch the embedded-console GUI")
    console.print()
    console.print("[bold]Options:[/bold]")
    console.print(
        "  [cyan]-s, --serial[/cyan]    Target device serial (required when >1 device attached)"
    )
    console.print("  [cyan]--models[/cyan] PATH   Alternate models.yaml registry")
    console.print("  [cyan]--version[/cyan]       Show version")
    console.print("  [cyan]-h, --help[/cyan]      Show this help")
    console.print()
    console.print("[bold]Examples:[/bold]")
    console.print("  [dim]holi-frp start[/dim]")
    console.print("  [dim]holi-frp start -s 12345678[/dim]")
    console.print("  [dim]holi-frp gui[/dim]")
    console.print()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="holi-frp",
        description="",
        add_help=False,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("-h", "--help", action="store_true", help=argparse.SUPPRESS)
    sub = parser.add_subparsers(dest="command", metavar="")
    start = sub.add_parser("start", help="Run the guided FRP-recovery wizard", add_help=False)
    start.add_argument("--models", default=None, help=argparse.SUPPRESS)
    start.add_argument("-s", "--serial", default=None, help=argparse.SUPPRESS)
    start.add_argument("-h", "--help", action="store_true", help=argparse.SUPPRESS)
    gui_parser = sub.add_parser("gui", help="Launch the embedded-console GUI", add_help=False)
    gui_parser.add_argument("-h", "--help", action="store_true", help=argparse.SUPPRESS)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.help or args.command in {None, "start"} and getattr(args, "help", False):
        _styled_help(parser)
        return 0

    if args.command == "gui":
        from holifrp.gui import main as gui_main

        return gui_main()

    if args.command != "start":
        _styled_help(parser)
        return 1

    registry = Registry(path=args.models) if args.models else Registry()
    probe = DeviceProbe(serial=args.serial, registered_serial=REGISTERED_SERIAL)
    Wizard(probe=probe, registry=registry, print_fn=console.print).run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
