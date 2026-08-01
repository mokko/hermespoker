"""Card, Deck, and 7-card poker hand evaluation."""

from __future__ import annotations

import random
from collections import Counter
from functools import total_ordering

RANKS = "23456789TJQKA"
SUITS = "shdc"
RANK_VALUE = {r: i for i, r in enumerate(RANKS, start=2)}  # 2→2 … A→14

# Emoji suit symbols for display
SUIT_EMOJI = {"s": "♠️", "h": "♥️", "d": "♦️", "c": "♣️"}
RANK_DISPLAY = {"T": "10"}  # T displays as 10


@total_ordering
class Card:
    __slots__ = ("rank", "suit")

    def __init__(self, rank: str, suit: str) -> None:
        assert rank in RANKS and suit in SUITS
        self.rank = rank
        self.suit = suit

    @property
    def value(self) -> int:
        return RANK_VALUE[self.rank]

    @classmethod
    def from_str(cls, s: str) -> "Card":
        return cls(s[0], s[1])

    def to_str(self) -> str:
        """Raw format for serialization: 'Ks', 'Th', etc."""
        return self.rank + self.suit

    def __str__(self) -> str:
        rank = RANK_DISPLAY.get(self.rank, self.rank)
        return f"{rank}{SUIT_EMOJI[self.suit]}"

    def __repr__(self) -> str:
        return f"Card({self.rank}{self.suit})"

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Card) and self.rank == other.rank and self.suit == other.suit

    def __hash__(self) -> int:
        return hash((self.rank, self.suit))

    def __lt__(self, other: "Card") -> bool:
        return self.value < other.value


class Deck:
    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)
        self.cards: list[Card] = [Card(r, s) for r in RANKS for s in SUITS]
        self._rng.shuffle(self.cards)

    def draw(self) -> Card:
        return self.cards.pop()

    def draw_n(self, n: int) -> list[Card]:
        return [self.draw() for _ in range(n)]


# ── hand evaluation ────────────────────────────────────────────────────
# Categories (higher = better)
# 9 straight flush, 8 four of a kind, 7 full house, 6 flush, 5 straight,
# 4 three of a kind, 3 two pair, 2 one pair, 1 high card

def _straight(ranks: list[int]) -> int | None:
    """Return the high card of a straight if *ranks* (sorted desc, unique) contains one."""
    uniq = sorted(set(ranks), reverse=True)
    if len(uniq) < 5:
        return None
    # Sliding window of 5
    for i in range(len(uniq) - 4):
        if uniq[i] - uniq[i + 4] == 4:
            return uniq[i]
    # Wheel: A-2-3-4-5 (A=14 → treat 5 as high)
    if {14, 2, 3, 4, 5}.issubset(uniq):
        return 5
    return None


@total_ordering
class HandRank:
    """Immutable comparable poker hand rank."""

    __slots__ = ("category", "tiebreak")

    def __init__(self, category: int, tiebreak: tuple[int, ...]) -> None:
        self.category = category
        self.tiebreak = tiebreak

    def __eq__(self, other: object) -> bool:
        return isinstance(other, HandRank) and self.category == other.category and self.tiebreak == other.tiebreak

    def __lt__(self, other: "HandRank") -> bool:
        if self.category != other.category:
            return self.category < other.category
        return self.tiebreak < other.tiebreak

    def __repr__(self) -> str:
        return f"HandRank({self.category}, {self.tiebreak})"


CATEGORY_NAMES = {
    9: "straight flush",
    8: "four of a kind",
    7: "full house",
    6: "flush",
    5: "straight",
    4: "three of a kind",
    3: "two pair",
    2: "one pair",
    1: "high card",
}


def hand_rank(cards: list[Card]) -> HandRank:
    """Best 5-card hand from up to 7 cards."""
    ranks = sorted((c.value for c in cards), reverse=True)
    suits = [c.suit for c in cards]

    suit_counts = Counter(suits)
    flush_suit = None
    for s, cnt in suit_counts.items():
        if cnt >= 5:
            flush_suit = s
            break

    # straight flush
    if flush_suit:
        flush_ranks = sorted((c.value for c in cards if c.suit == flush_suit), reverse=True)
        sf_high = _straight(flush_ranks)
        if sf_high:
            return HandRank(9, (sf_high,))

    # four of a kind
    rank_counts = Counter(ranks)
    quad = None
    for r, cnt in rank_counts.most_common():
        if cnt == 4:
            quad = r
            break
    if quad is not None:
        kicker = max(r for r in ranks if r != quad)
        return HandRank(8, (quad, kicker))

    # full house
    trips = sorted([r for r, cnt in rank_counts.items() if cnt == 3], reverse=True)
    pairs = sorted([r for r, cnt in rank_counts.items() if cnt == 2], reverse=True)
    if trips:
        trip = trips[0]
        # second trip counts as a pair
        pair_candidates = pairs + trips[1:]
        if pair_candidates:
            pair = max(pair_candidates)
            return HandRank(7, (trip, pair))

    # flush
    if flush_suit:
        flush_ranks = sorted((c.value for c in cards if c.suit == flush_suit), reverse=True)[:5]
        return HandRank(6, tuple(flush_ranks))

    # straight
    st_high = _straight(ranks)
    if st_high:
        return HandRank(5, (st_high,))

    # three of a kind
    if trips:
        trip = trips[0]
        kickers = sorted((r for r in ranks if r != trip), reverse=True)[:2]
        return HandRank(4, (trip, *kickers))

    # two pair
    if len(pairs) >= 2:
        p1, p2 = pairs[0], pairs[1]
        kicker = max(r for r in ranks if r != p1 and r != p2)
        return HandRank(3, (p1, p2, kicker))

    # one pair
    if len(pairs) == 1:
        p = pairs[0]
        kickers = sorted((r for r in ranks if r != p), reverse=True)[:3]
        return HandRank(2, (p, *kickers))

    # high card
    return HandRank(1, tuple(ranks[:5]))


def best_five_label(cards: list[Card]) -> str:
    return CATEGORY_NAMES[hand_rank(cards).category]
