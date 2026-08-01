# HermesPoker

Five-Card Draw poker playable via Hermes Agent on Telegram.

## Setup

```bash
cd ~/py/hermespoker
python3 -m venv .venv
.venv/bin/pip install -e .
```

## Play

```bash
# Start a new game (interactive)
.venv/bin/poker new

# Start non-interactively
.venv/bin/poker new --names Alice Bob --hero Maurice

# Actions
.venv/bin/poker check       # check (pass)
.venv/bin/poker call        # call the current bet
.venv/bin/poker bet 10      # bet/raise to $10 (max $25)
.venv/bin/poker fold        # fold
.venv/bin/poker draw 1 3 5  # discard cards at positions 1, 3, 5
.venv/bin/poker draw        # stand pat (keep all cards)
.venv/bin/poker status      # show game state
.venv/bin/poker hand        # show your hand
```

## Rules

- **Game:** Five-Card Draw
- **Players:** 2-5 (one human + AI opponents)
- **Starting stack:** $100
- **Ante:** $10
- **Max bet/raise:** $25 ($5 increments: 5, 10, 15, 20, 25)
- **Dealer** rotates each hand

## Play via Telegram

Tell your Hermes bot:
- "start a poker game with Alice and Bob"
- "check" / "call" / "bet 10" / "fold" / "draw 1 3"

Separate save files per Hermes profile via `POKER_SAVE` env var.

## License

MIT
