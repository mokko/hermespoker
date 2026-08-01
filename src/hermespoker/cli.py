"""Command-line interface for Five-Card Draw poker.

Usage:
  poker new              — start a new game (prompts for players)
  poker status           — show current game state
  poker check            — check (pass)
  poker call             — call the current bet
  poker bet <amount>     — bet or raise to <amount> (max $25)
  poker fold             — fold the hand
  poker draw <indices>   — discard cards at 0-based indices (e.g. `poker draw 0 2 4`)
                            `poker draw` with no args = stand pat (keep all)
  poker hand             — show your hand
"""

from __future__ import annotations

import argparse
import sys

from rich.console import Console
from rich.panel import Panel

from . import persistence
from .game import GameState, new_match, status_text, human_check, human_call, human_bet, human_fold, human_draw, MIN_PLAYERS, MAX_PLAYERS

console = Console()


def _print_state(state: GameState, reveal: bool = False) -> None:
    console.print(Panel(status_text(state, reveal_all=reveal), title="Five-Card Draw", border_style="green"))


def cmd_new(args: argparse.Namespace) -> int:
    console.print("[bold]Five-Card Draw Poker[/bold]")
    console.print(f"Starting stack: $100. Max bet/raise: $25 ($5 increments). Ante: $10.\n")

    # Non-interactive mode via --names
    if args.names:
        hero_name = args.hero or "You"
        ai_names = args.names
        count = 1 + len(ai_names)
        if count < MIN_PLAYERS or count > MAX_PLAYERS:
            console.print(f"[red]Total players must be {MIN_PLAYERS}-{MAX_PLAYERS}. You gave {len(ai_names)} AI opponents.[/red]")
            return 1
        state = new_match(names=ai_names, hero_name=hero_name)
        persistence.save(state, args.save)
        console.print()
        _print_state(state)
        return 0

    # Interactive mode
    while True:
        try:
            count = int(console.input(f"How many players? ({MIN_PLAYERS}-{MAX_PLAYERS}): ").strip())
        except (ValueError, EOFError):
            console.print("[red]Invalid input.[/red]")
            continue
        if MIN_PLAYERS <= count <= MAX_PLAYERS:
            break
        console.print(f"[red]Must be {MIN_PLAYERS}-{MAX_PLAYERS}.[/red]")

    ai_count = count - 1
    names: list[str] = []
    if ai_count > 0:
        console.print(f"\nEnter names for {ai_count} AI opponent(s):")
        for i in range(ai_count):
            while True:
                name = console.input(f"  AI player {i+1} name: ").strip()
                if name:
                    names.append(name)
                    break
                console.print("[red]Name cannot be empty.[/red]")

    hero_name = console.input("\nYour name (default: You): ").strip() or "You"
    state = new_match(names=names, hero_name=hero_name)
    persistence.save(state, args.save)
    console.print()
    _print_state(state)
    return 0


def cmd_status(args: argparse.Namespace) -> int:
    state = persistence.load(args.save)
    if state is None:
        console.print("[yellow]No active game. Run `poker new` to start one.[/yellow]")
        return 1
    _print_state(state, reveal=state.finished)
    return 0


def cmd_check(args: argparse.Namespace) -> int:
    state = persistence.load(args.save)
    if state is None:
        console.print("[yellow]No active game.[/yellow]")
        return 1
    msg = human_check(state)
    if msg.startswith("Not your turn") or msg.startswith("You can't check"):
        console.print(f"[red]{msg}[/red]")
        _print_state(state)
        return 1
    persistence.save(state, args.save)
    _print_state(state, reveal=state.finished)
    return 0


def cmd_call(args: argparse.Namespace) -> int:
    state = persistence.load(args.save)
    if state is None:
        console.print("[yellow]No active game.[/yellow]")
        return 1
    msg = human_call(state)
    if msg.startswith("Not your turn") or msg.startswith("Nothing to call"):
        console.print(f"[red]{msg}[/red]")
        _print_state(state)
        return 1
    persistence.save(state, args.save)
    _print_state(state, reveal=state.finished)
    return 0


def cmd_bet(args: argparse.Namespace) -> int:
    state = persistence.load(args.save)
    if state is None:
        console.print("[yellow]No active game.[/yellow]")
        return 1
    msg = human_bet(state, args.amount)
    if msg.startswith("Not your turn") or msg.startswith("Max bet") or msg.startswith("Must bet") or msg.startswith("You only"):
        console.print(f"[red]{msg}[/red]")
        _print_state(state)
        return 1
    persistence.save(state, args.save)
    _print_state(state, reveal=state.finished)
    return 0


def cmd_fold(args: argparse.Namespace) -> int:
    state = persistence.load(args.save)
    if state is None:
        console.print("[yellow]No active game.[/yellow]")
        return 1
    msg = human_fold(state)
    if msg.startswith("Not your turn"):
        console.print(f"[red]{msg}[/red]")
        _print_state(state)
        return 1
    persistence.save(state, args.save)
    _print_state(state, reveal=state.finished)
    return 0


def cmd_draw(args: argparse.Namespace) -> int:
    state = persistence.load(args.save)
    if state is None:
        console.print("[yellow]No active game.[/yellow]")
        return 1
    msg = human_draw(state, args.indices)
    if msg.startswith("Not in draw") or msg.startswith("Not your turn") or msg.startswith("Invalid") or msg.startswith("Duplicate"):
        console.print(f"[red]{msg}[/red]")
        _print_state(state)
        return 1
    persistence.save(state, args.save)
    _print_state(state, reveal=state.finished)
    return 0


def cmd_hand(args: argparse.Namespace) -> int:
    state = persistence.load(args.save)
    if state is None:
        console.print("[yellow]No active game.[/yellow]")
        return 1
    h = state.human()
    cards = ' '.join(str(c) for c in h.hand) or '—'
    console.print(f"[bold]Your hand:[/bold] {cards}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="poker", description="Five-Card Draw poker against AI opponents.")
    parser.add_argument("--save", default=str(persistence.DEFAULT_SAVE), help=f"Save file path (default: {persistence.DEFAULT_SAVE})")
    sub = parser.add_subparsers(dest="command", required=True)

    p_new = sub.add_parser("new", help="Start a new game (prompts for players, or use --names)")
    p_new.add_argument("--names", nargs="*", help="AI opponent names (non-interactive mode)")
    p_new.add_argument("--hero", help="Your name (default: You)")
    p_new.set_defaults(func=cmd_new)
    sub.add_parser("status", help="Show current game state").set_defaults(func=cmd_status)
    sub.add_parser("check", help="Check (pass)").set_defaults(func=cmd_check)
    sub.add_parser("call", help="Call the current bet").set_defaults(func=cmd_call)
    p_bet = sub.add_parser("bet", help="Bet or raise to an amount (max 25)")
    p_bet.add_argument("amount", type=int, help="Total bet amount for this round")
    p_bet.set_defaults(func=cmd_bet)
    sub.add_parser("fold", help="Fold the hand").set_defaults(func=cmd_fold)
    p_draw = sub.add_parser("draw", help="Discard cards at 1-based positions (no args = stand pat / keep all)")
    p_draw.add_argument("indices", nargs="*", type=int, help="Card positions to discard (1-5)")
    p_draw.set_defaults(func=cmd_draw)
    sub.add_parser("hand", help="Show your hand").set_defaults(func=cmd_hand)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
