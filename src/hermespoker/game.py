"""Five-Card Draw poker game logic.

2-5 players, one human + AI opponents.
Starting stack: $100. Max bet/raise: $25. Ante: $1.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional

from .cards import Card, Deck, hand_rank, best_five_label

ANTE = 10
STARTING_STACK = 100
MAX_BET = 25
BET_INCREMENT = 5
MAX_PLAYERS = 5
MIN_PLAYERS = 2


class Street(Enum):
    DEAL = "deal"
    BET1 = "bet1"          # first betting round
    DRAW = "draw"          # discard & draw phase
    BET2 = "bet2"          # second betting round
    SHOWDOWN = "showdown"
    FOLDED = "folded"      # everyone but one folded


@dataclass
class Player:
    name: str
    is_ai: bool
    stack: int = STARTING_STACK
    hand: list[Card] = field(default_factory=list)
    bet: int = 0               # committed this betting round
    total_committed: int = 0   # committed this deal (for pot accounting)
    folded: bool = False
    all_in: bool = False
    acted: bool = False        # acted in current betting round
    discarded: bool = False    # has completed draw phase


@dataclass
class GameState:
    players: list[Player]
    deck: Deck
    pot: int = 0
    current_bet: int = 0      # highest bet in the current round
    street: Street = Street.DEAL
    dealer_idx: int = 0
    to_act_idx: int = 0
    last_action: str = ""
    hand_number: int = 1
    log: list[str] = field(default_factory=list)
    finished: bool = False
    winner_idx: Optional[int] = None

    # ── serialisation ──────────────────────────────────────────────────
    def to_dict(self) -> dict:
        return {
            "players": [_player_to_dict(p) for p in self.players],
            "deck": [c.to_str() for c in self.deck.cards],
            "pot": self.pot,
            "current_bet": self.current_bet,
            "street": self.street.value,
            "dealer_idx": self.dealer_idx,
            "to_act_idx": self.to_act_idx,
            "last_action": self.last_action,
            "hand_number": self.hand_number,
            "log": self.log[-40:],
            "finished": self.finished,
            "winner_idx": self.winner_idx,
        }

    @classmethod
    def from_dict(cls, d: dict) -> "GameState":
        gs = cls(
            players=[_player_from_dict(p) for p in d["players"]],
            deck=Deck(),
            pot=d["pot"],
            current_bet=d["current_bet"],
            street=Street(d["street"]),
            dealer_idx=d["dealer_idx"],
            to_act_idx=d["to_act_idx"],
            last_action=d.get("last_action", ""),
            hand_number=d.get("hand_number", 1),
            log=d.get("log", []),
            finished=d.get("finished", False),
            winner_idx=d.get("winner_idx"),
        )
        gs.deck.cards = [Card.from_str(s) for s in d["deck"]]
        return gs

    def active_players(self) -> list[Player]:
        return [p for p in self.players if not p.folded]

    def human(self) -> Player:
        return next(p for p in self.players if not p.is_ai)


def _player_to_dict(p: Player) -> dict:
    return {
        "name": p.name, "is_ai": p.is_ai, "stack": p.stack,
        "hand": [c.to_str() for c in p.hand], "bet": p.bet,
        "total_committed": p.total_committed, "folded": p.folded,
        "all_in": p.all_in, "acted": p.acted, "discarded": p.discarded,
    }


def _player_from_dict(d: dict) -> Player:
    return Player(
        name=d["name"], is_ai=d["is_ai"], stack=d["stack"],
        hand=[Card.from_str(s) for s in d.get("hand", [])],
        bet=d["bet"], total_committed=d["total_committed"],
        folded=d["folded"], all_in=d["all_in"],
        acted=d.get("acted", False), discarded=d.get("discarded", False),
    )


# ── new match / new hand ──────────────────────────────────────────────

def new_match(names: list[str], hero_name: str = "You") -> GameState:
    players = [Player(name=hero_name, is_ai=False)]
    for n in names:
        players.append(Player(name=n, is_ai=True))
    state = GameState(players=players, deck=Deck())
    _start_hand(state)
    # Trigger AI if it's their turn on the first hand
    if not state.finished and state.players[state.to_act_idx].is_ai:
        _ai_act(state, state.players[state.to_act_idx])
        _post_action(state)
    return state


def _start_hand(state: GameState) -> None:
    if sum(1 for p in state.players if p.stack > 0) < 2:
        state.finished = True
        winner = max(state.players, key=lambda p: p.stack)
        state.last_action = f"Game over! {winner.name} wins with ${winner.stack}."
        state.log.append(state.last_action)
        return

    state.deck = Deck()
    state.pot = 0
    state.current_bet = 0
    state.street = Street.DEAL
    state.winner_idx = None
    for p in state.players:
        p.hand = []
        p.bet = 0
        p.total_committed = 0
        p.folded = p.stack <= 0  # busted players sit out
        p.all_in = False
        p.acted = False
        p.discarded = False

    # Ante
    for p in state.players:
        if p.folded:
            continue
        ante = min(ANTE, p.stack)
        p.stack -= ante
        p.total_committed += ante
        state.pot += ante

    # Deal 5 cards each
    for _ in range(5):
        for p in state.players:
            if not p.folded:
                p.hand.append(state.deck.draw())

    state.street = Street.BET1
    state.current_bet = 0
    # Action starts left of dealer
    state.to_act_idx = _next_active(state, state.dealer_idx)
    state.log.append(f"--- Hand {state.hand_number} ---")
    state.log.append(f"Ante ${ANTE} from each player. Pot: ${state.pot}.")
    state.last_action = f"Hand {state.hand_number} dealt. Ante ${ANTE} each. {state.players[state.to_act_idx].name} to act."
    # Do NOT trigger AI here — _post_action loop handles it.


def _next_active(state: GameState, after_idx: int) -> int:
    n = len(state.players)
    for i in range(1, n + 1):
        idx = (after_idx + i) % n
        p = state.players[idx]
        if not p.folded and not p.all_in:
            return idx
    return after_idx


# ── betting actions ───────────────────────────────────────────────────

def _commit(p: Player, amount: int, state: GameState) -> int:
    amount = min(amount, p.stack)
    p.stack -= amount
    p.bet += amount
    p.total_committed += amount
    state.pot += amount
    if p.stack == 0:
        p.all_in = True
    return amount


def _round_complete(state: GameState) -> bool:
    active = [p for p in state.players if not p.folded]
    if len(active) <= 1:
        return True
    return all(p.acted or p.all_in for p in active) and all(
        p.bet == state.current_bet or p.all_in or p.folded for p in state.players
    )


def _advance(state: GameState) -> None:
    """Advance to the next street or phase."""
    active = [p for p in state.players if not p.folded]
    if len(active) == 1:
        _award_to(state, active[0])
        return

    # Reset for next round
    for p in state.players:
        p.bet = 0
        p.acted = False
    state.current_bet = 0

    if state.street == Street.BET1:
        state.street = Street.DRAW
        state.last_action = "Draw phase: discard 0-5 cards."
        # Reset discarded flag for draw phase
        for p in state.players:
            p.discarded = False
        # Start draw from left of dealer
        state.to_act_idx = _next_active(state, state.dealer_idx)
        state.log.append("--- DRAW ---")
        _advance_draw(state)
    elif state.street == Street.BET2:
        state.street = Street.SHOWDOWN
        _showdown(state)
    elif state.street == Street.DRAW:
        state.street = Street.BET2
        state.to_act_idx = _next_active(state, state.dealer_idx)
        state.last_action = "Second betting round."
        state.log.append("--- BET 2 ---")
        # _post_action loop (caller) will handle AI acting on BET2.


def _maybe_ai_act(state: GameState) -> None:
    """If the player to act is AI, make them act. Uses the iterative _post_action loop."""
    if state.finished or state.street in (Street.SHOWDOWN, Street.FOLDED):
        return
    p = state.players[state.to_act_idx]
    if not p.is_ai or p.folded or p.all_in:
        return
    _ai_act(state, p)
    _post_action(state)


def _ai_act(state: GameState, p: Player) -> None:
    """Simple AI betting decision."""
    to_call = state.current_bet - p.bet
    strength = _hand_strength(p.hand)
    roll = random.random()

    if to_call == 0:
        # Can check or bet
        if strength > 0.55 and roll < 0.5:
            bet = min(MAX_BET, max(BET_INCREMENT, int(state.pot * (0.3 + 0.3 * roll) // BET_INCREMENT * BET_INCREMENT)))
            bet = max(BET_INCREMENT, bet)  # at least $5
            bet = min(bet, p.stack)
            # Snap to $5 increment
            bet = (bet // BET_INCREMENT) * BET_INCREMENT
            if bet < BET_INCREMENT:
                # Can't afford minimum bet — check instead
                p.acted = True
                state.log.append(f"{p.name} checks.")
                state.last_action = f"{p.name} checks."
            else:
                _commit(p, bet, state)
                state.current_bet = p.bet
                p.acted = True
                state.log.append(f"{p.name} bets ${bet}.")
                state.last_action = f"{p.name} bets ${bet}."
        else:
            p.acted = True
            state.log.append(f"{p.name} checks.")
            state.last_action = f"{p.name} checks."
    else:
        if strength < 0.25 and roll < 0.8 and to_call > 2:
            p.folded = True
            p.acted = True
            state.log.append(f"{p.name} folds.")
            state.last_action = f"{p.name} folds."
        elif strength > 0.7 and roll < 0.35 and p.stack > to_call + BET_INCREMENT:
            raise_to = min(state.current_bet + MAX_BET, p.bet + p.stack)
            # Snap to $5 increment
            raise_to = (raise_to // BET_INCREMENT) * BET_INCREMENT
            raise_to = max(state.current_bet + BET_INCREMENT, raise_to)
            _commit(p, raise_to - p.bet, state)
            state.current_bet = p.bet
            p.acted = True
            # Reopen round
            for q in state.players:
                if q is not p and not q.folded and not q.all_in:
                    q.acted = False
            state.log.append(f"{p.name} raises to ${raise_to}.")
            state.last_action = f"{p.name} raises to ${raise_to}."
        else:
            committed = _commit(p, to_call, state)
            p.acted = True
            state.log.append(f"{p.name} calls ${committed}.")
            state.last_action = f"{p.name} calls ${committed}."


def _post_action(state: GameState) -> None:
    """After any action, check if round is done or pass to next player. Iterative.

    This is the single main loop that drives all AI actions and street/hand
    transitions. It never recurses — everything is inline.
    """
    guard = 0
    while guard < 10000:
        guard += 1
        if state.finished or state.street in (Street.SHOWDOWN, Street.FOLDED):
            return
        # If round complete, advance street
        if _round_complete(state):
            _advance(state)
            continue  # loop back: maybe AI acts on new street, or round is complete again
        # Not complete → next player to act
        state.to_act_idx = _next_active(state, state.to_act_idx)
        p = state.players[state.to_act_idx]
        state.last_action += f" {p.name} to act."
        if not p.is_ai or p.folded or p.all_in:
            return
        _ai_act(state, p)


# ── human actions ─────────────────────────────────────────────────────

def human_check(state: GameState) -> str:
    h = state.human()
    if state.players[state.to_act_idx] is not h:
        return "Not your turn."
    if state.current_bet > h.bet:
        return f"You can't check — call ${state.current_bet - h.bet} or fold."
    h.acted = True
    state.log.append(f"{h.name} checks.")
    state.last_action = f"{h.name} checks."
    _post_action(state)
    return state.last_action


def human_call(state: GameState) -> str:
    h = state.human()
    if state.players[state.to_act_idx] is not h:
        return "Not your turn."
    to_call = state.current_bet - h.bet
    if to_call <= 0:
        return "Nothing to call. Use `poker check`."
    committed = _commit(h, to_call, state)
    h.acted = True
    state.log.append(f"{h.name} calls ${committed}.")
    state.last_action = f"{h.name} calls ${committed}."
    _post_action(state)
    return state.last_action


def human_bet(state: GameState, amount: int) -> str:
    """Bet (when no current bet) or raise to *amount* total."""
    h = state.human()
    if state.players[state.to_act_idx] is not h:
        return "Not your turn."
    if amount > MAX_BET:
        return f"Max bet/raise is ${MAX_BET}."
    if amount % BET_INCREMENT != 0:
        return f"Bets must be in ${BET_INCREMENT} increments: 5, 10, 15, 20, 25."
    if amount <= state.current_bet:
        return f"Must bet above current bet (${state.current_bet}). Use `poker call`."
    to_add = amount - h.bet
    if to_add > h.stack:
        return f"You only have ${h.stack} chips. Max bet: ${h.bet + h.stack}."
    _commit(h, to_add, state)
    state.current_bet = h.bet
    h.acted = True
    for q in state.players:
        if q is not h and not q.folded and not q.all_in:
            q.acted = False
    if state.current_bet == h.bet and state.street == Street.BET1 and state.current_bet <= ANTE:
        state.log.append(f"{h.name} bets ${amount}.")
        state.last_action = f"{h.name} bets ${amount}."
    else:
        state.log.append(f"{h.name} raises to ${amount}.")
        state.last_action = f"{h.name} raises to ${amount}."
    _post_action(state)
    return state.last_action


def human_fold(state: GameState) -> str:
    h = state.human()
    if state.players[state.to_act_idx] is not h:
        return "Not your turn."
    h.folded = True
    h.acted = True
    state.log.append(f"{h.name} folds.")
    state.last_action = f"{h.name} folds."
    _post_action(state)
    return state.last_action


def human_draw(state: GameState, indices: list[int]) -> str:
    """Discard cards at *indices* (1-based, 1-5) and draw replacements. Empty list = stand pat (keep all)."""
    h = state.human()
    if state.street != Street.DRAW:
        return "Not in draw phase."
    if state.players[state.to_act_idx] is not h:
        return f"Not your turn — {state.players[state.to_act_idx].name} to draw."
    if len(indices) > 5 or any(i < 1 or i > 5 for i in indices):
        return "Invalid card positions (1-5)."
    if len(set(indices)) != len(indices):
        return "Duplicate positions."
    # Convert 1-based to 0-based, sort descending so pop() doesn't shift indices
    zero_indices = sorted([i - 1 for i in set(indices)], reverse=True)
    for i in zero_indices:
        h.hand.pop(i)
    for _ in range(len(zero_indices)):
        h.hand.append(state.deck.draw())
    h.discarded = True
    n = len(zero_indices)
    if n == 0:
        state.log.append(f"{h.name} stands pat.")
        state.last_action = f"{h.name} stands pat."
    else:
        state.log.append(f"{h.name} discards {n} card(s).")
        state.last_action = f"{h.name} discards {n} card(s)."
    _advance_draw(state)
    return state.last_action


def _next_to_draw(state: GameState, after_idx: int) -> int | None:
    """Next player who still needs to draw. Returns None if all done."""
    n = len(state.players)
    for i in range(1, n + 1):
        idx = (after_idx + i) % n
        p = state.players[idx]
        if not p.folded and not p.discarded:
            return idx
    return None


def _advance_draw(state: GameState) -> None:
    """After a player draws, move to next player's draw or to BET2. Iterative."""
    guard = 0
    while guard < 200:
        guard += 1
        nxt = _next_to_draw(state, state.to_act_idx)
        if nxt is None:
            # All drawn → BET2
            for p in state.players:
                p.bet = 0
                p.acted = False
            state.current_bet = 0
            state.street = Street.BET2
            state.to_act_idx = _next_active(state, state.dealer_idx)
            state.log.append("--- BET 2 ---")
            state.last_action = "Second betting round."
            # If AI is first to act on BET2, let it act then run _post_action loop.
            p = state.players[state.to_act_idx]
            if p.is_ai and not p.folded and not p.all_in and not state.finished:
                state.last_action += f" {p.name} to act."
                _ai_act(state, p)
                _post_action(state)
            return
        state.to_act_idx = nxt
        p = state.players[state.to_act_idx]
        state.last_action += f" {p.name} to draw."
        if not p.is_ai or p.folded:
            return
        # AI draws inline (do NOT call _ai_draw which would recurse back here)
        _do_ai_draw(state, p)


def _do_ai_draw(state: GameState, p: Player) -> None:
    """Simple AI draw strategy: keep pairs/trips/quads/high cards, discard the rest.

    Updates p.discarded and state log/last_action. Does NOT call _advance_draw
    — the caller's loop handles advancing to the next player.
    """
    keep = set()
    rank_counts: dict[str, list[int]] = {}
    for i, c in enumerate(p.hand):
        rank_counts.setdefault(c.rank, []).append(i)
    for rank, idxs in rank_counts.items():
        if len(idxs) >= 2:  # keep pairs, trips, quads
            keep.update(idxs)
    # Keep flush cards (if 4+ same suit)
    suit_counts: dict[str, list[int]] = {}
    for i, c in enumerate(p.hand):
        suit_counts.setdefault(c.suit, []).append(i)
    for suit, idxs in suit_counts.items():
        if len(idxs) >= 4:
            keep.update(idxs)
    # Keep high cards (J+)
    for i, c in enumerate(p.hand):
        if c.value >= 11:
            keep.add(i)
    discard_indices = [i for i in range(5) if i not in keep]
    # Discard at most 3 (don't break up made hands)
    if len(discard_indices) > 3:
        discard_indices = discard_indices[:3]
    for i in sorted(discard_indices, reverse=True):
        p.hand.pop(i)
    for _ in range(len(discard_indices)):
        p.hand.append(state.deck.draw())
    p.discarded = True
    n = len(discard_indices)
    if n == 0:
        state.log.append(f"{p.name} stands pat.")
        state.last_action = f"{p.name} stands pat."
    else:
        state.log.append(f"{p.name} discards {n}.")
        state.last_action = f"{p.name} discards {n}."
    # Caller (_advance_draw loop or human_draw) handles advancing.


# ── showdown ──────────────────────────────────────────────────────────

def _showdown(state: GameState) -> None:
    active = [p for p in state.players if not p.folded]
    state.log.append("--- SHOWDOWN ---")
    for p in active:
        state.log.append(f"{p.name}: {best_five_label(p.hand)} ({' '.join(str(c) for c in p.hand)})")
    best = max(active, key=lambda p: hand_rank(p.hand))
    state.log.append(f"{best.name} wins ${state.pot} with {best_five_label(best.hand)}.")
    state.last_action = f"Showdown! {best.name} wins ${state.pot} with {best_five_label(best.hand)}."
    _award_to(state, best)


def _award_to(state: GameState, winner: Player) -> None:
    winner.stack += state.pot
    state.pot = 0
    state.winner_idx = state.players.index(winner)
    _next_hand(state)


def _next_hand(state: GameState) -> None:
    alive = [p for p in state.players if p.stack > 0]
    if len(alive) <= 1:
        state.finished = True
        w = alive[0] if alive else max(state.players, key=lambda p: p.stack)
        state.last_action = f"Game over! {w.name} wins with ${w.stack}."
        state.log.append(state.last_action)
        return
    state.hand_number += 1
    # Advance dealer to next non-busted player
    n = len(state.players)
    for i in range(1, n + 1):
        idx = (state.dealer_idx + i) % n
        if state.players[idx].stack > 0:
            state.dealer_idx = idx
            break
    _start_hand(state)


def _hand_strength(hand: list[Card]) -> float:
    """Rough 0-1 strength estimate for 5-card hand."""
    cat = hand_rank(hand).category
    # cat 1=high card .. 9=straight flush
    base = (cat - 1) / 8.0
    # Boost for high cards within category
    max_rank = max(c.value for c in hand) / 14.0
    return min(1.0, base * 0.85 + max_rank * 0.15)


# ── status helpers ────────────────────────────────────────────────────

def status_text(state: GameState, reveal_all: bool = False) -> str:
    lines = []
    lines.append(f"=== Hand {state.hand_number} — {state.street.value.upper()} ===")
    lines.append(f"Pot: ${state.pot}    Current bet: ${state.current_bet}")
    for i, p in enumerate(state.players):
        marker = ""
        if i == state.dealer_idx:
            marker += " (D)"
        if i == state.to_act_idx and not state.finished:
            marker += " ←"
        if p.folded:
            marker += " [folded]"
        if p.all_in:
            marker += " [all-in]"
        cards = ' '.join(str(c) for c in p.hand) if (not p.is_ai or reveal_all or state.finished) else '🂠 ' * len(p.hand)
        lines.append(f"  {p.name}: ${p.stack} (bet ${p.bet}){marker}  [{cards}]")
    if state.finished:
        lines.append(state.last_action)
    else:
        lines.append(f"To act: {state.players[state.to_act_idx].name}")
    if state.last_action:
        lines.append(f"Last: {state.last_action}")
    return "\n".join(lines)
