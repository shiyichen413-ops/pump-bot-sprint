"""Pump.fun Bot Sprint — aggressive paper bot (make.fun entry).

Ranked by net PnL, best first. There is no prize for looking
smooth here: the bot that ends the 6-hour window with the most SOL
wins. So this bot hunts the big moves and rides them:

- Bigger stakes (0.15 SOL) on the strongest flow it can find.
- Loose entries: a coin only needs a real pulse of buyers and a
  price that has started to move; catching the move early matters
  more than waiting for proof.
- Let winners run: take profit only at 2x, with a wide trailing
  stop that gives a pump room to breathe, and a long hold window
  so a runner is not sold while it is still climbing.
- Still cuts the hopeless ones fast: a 40% loss is out, and a
  position that goes nowhere is closed after about 7 hours.

Separately it runs tiny 0.02 SOL probe round trips on fresh coins,
only to clear the competition guardrail (round trips of at least
0.01 SOL on at least 20 distinct mints, max drawdown 50%).
Position sizes stay small next to the 10 SOL paper capital, which
keeps drawdown shallow by construction.

Everything is deterministic: decisions depend only on slot numbers
and the event stream, never on the clock or on randomness, so the
two grading runs produce identical action logs.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))

import makefun_bot  # noqa: E402

SOL = makefun_bot.LAMPORTS_PER_SOL

# --- tape windows (slots; roughly 16,800 slots per hour) ---
LOOKBACK = 6000             # trades remembered per coin
SIGNAL_LOOKBACK = 4500      # window the entry signal reads

# --- entries: catch the move early, demand only a real pulse ---
EARLIEST_AGE = 2000         # coins may be bought sooner than usual
MIN_TRADES = 10
MIN_BUYERS = 4
MIN_BUY_FLOW = SOL          # 1 SOL of buy flow inside the window
BUY_OVER_SELL = 1.5         # buys must beat sells, not dominate them
MIN_MOVE = 1.05             # price up at least 5% across the window
MIN_REAL_DEPTH = 3 * SOL    # curve must hold some real depth
STAKE = 15 * SOL // 100     # 0.15 SOL per position: swing for it
CASH_MIN = SOL              # never let free cash fall below 1 SOL
REBUY_WAIT = 8000           # short cooldown: a coin can be re-bought
                            # quickly if the flow comes back

# --- exits: ride winners, dump losers, never sit on a dead coin ---
TAKE = 2.00                 # let it double before banking
CUT = 0.60                  # out at -40%
TRAIL_ON = 1.50             # trailing stop arms at +50%
TRAIL_KEEP = 0.70           # and fires at 70% of the peak value
HOLD_MAX = 120000           # about 7 hours: runners get time

# --- guardrail probes: tiny, fast, only to clear the 20-coin bar ---
PROBE_STAKE = 2 * SOL // 100    # 0.02 SOL, above the 0.01 SOL bar
PROBE_COUNT = 20                # distinct coins to round-trip
PROBE_SPACING = 1500            # slots between probe buys
PROBE_SIMULT = 2
PROBE_EXIT_AFTER = 3000         # slots, then sell whatever happened
PROBE_BUYS_MIN = 3

SLIPPAGE_CAP = 3000


class PnlBot:
    """Tape, signals and exits for one aggressive paper bot."""

    def __init__(self):
        # mint -> list of (slot, is_buy, sol_amount, user, price)
        self.history = {}
        self.first_seen_price = {}
        self.peak = {}          # mint -> best value ratio seen while held
        self.opened = {}        # mint -> slot the position opened
        self.cost = {}          # mint -> lamports spent on the position
        self.closed_at = {}     # mint -> slot its last position closed
        self.probing = set()    # mints currently held as probes
        self.trips = 0
        self.last_probe_slot = -10 ** 9
        self.last_exit_ratio = {}  # mint -> value ratio at its last exit

    @staticmethod
    def price(curve):
        """Spot price in lamports per token unit from virtual reserves."""
        if curve is None or curve.virtual_token_reserves <= 0:
            return 0.0
        return curve.virtual_quote_reserves / curve.virtual_token_reserves

    def record(self, state, batch):
        """Fold this batch's trade events into the per-coin tape."""
        slot = batch["slot"]
        cutoff = slot - LOOKBACK
        for e in batch["events"]:
            if e["event"] != "TradeEvent":
                continue
            mint = e["mint"]
            p = self.price(state.curves.get(mint))
            rows = self.history.get(mint)
            if rows is None:
                rows = self.history[mint] = []
                self.first_seen_price[mint] = p
            rows.append((e["slot"], bool(e["is_buy"]), int(e["sol_amount"]),
                         e["user"], p))
            while rows and rows[0][0] < cutoff:
                rows.pop(0)
            if rows:
                self.first_seen_price[mint] = rows[0][4]

    def window(self, mint, slot):
        """Aggregate the signal window: (trades, buy_sol, sell_sol, buyers)."""
        rows = self.history.get(mint)
        if not rows:
            return None
        cutoff = slot - SIGNAL_LOOKBACK
        n = 0
        bought = 0
        sold = 0
        buyers = set()
        for s, is_buy, amount, user, _p in rows:
            if s < cutoff:
                continue
            n += 1
            if is_buy:
                bought += amount
                buyers.add(user)
            else:
                sold += amount
        if n == 0:
            return None
        return n, bought, sold, len(buyers)

    def hot(self, state, mint, slot):
        """True when a coin shows a real pulse of rising buy flow."""
        curve = state.curves.get(mint)
        if curve is None or curve.complete or curve.created_slot is None:
            return False
        if slot - curve.created_slot < EARLIEST_AGE:
            return False
        if curve.real_quote_reserves < MIN_REAL_DEPTH:
            return False
        stats = self.window(mint, slot)
        if stats is None:
            return False
        n, bought, sold, buyers = stats
        if n < MIN_TRADES or buyers < MIN_BUYERS or bought < MIN_BUY_FLOW:
            return False
        if bought < BUY_OVER_SELL * max(sold, 1):
            return False
        start = self.first_seen_price.get(mint, 0.0)
        now = self.price(curve)
        if start <= 0.0 or now < start * MIN_MOVE:
            return False
        return True

    def close_book(self, state):
        """Count a round trip when a bought coin leaves the book."""
        for mint in list(self.cost):
            if mint in state.positions:
                continue
            spent = self.cost.pop(mint)
            self.probing.discard(mint)
            self.peak.pop(mint, None)
            self.opened.pop(mint, None)
            self.closed_at[mint] = state.slot
            if spent >= SOL // 100:
                self.trips += 1

    def exits(self, state, slot):
        """Sell orders for held positions that hit an exit rule."""
        out = []
        selling = {p.order["mint"] for p in state.pending.values()
                   if p.order["side"] == "sell"}
        for mint, holding in state.positions.items():
            if mint in selling or holding.token_amount <= 0:
                continue
            curve = state.curves.get(mint)
            if curve is None or curve.complete:
                continue
            now = self.price(curve)
            if now <= 0.0 or holding.cost_lamports <= 0:
                continue
            ratio = (now * holding.token_amount) / holding.cost_lamports
            best = self.peak.get(mint, ratio)
            if ratio > best:
                best = self.peak[mint] = ratio
            age = slot - self.opened.get(mint, slot)
            probe = mint in self.probing
            hit = (
                ratio >= TAKE
                or ratio <= CUT
                or (best >= TRAIL_ON and ratio <= best * TRAIL_KEEP)
                or age >= HOLD_MAX
                or (probe and age >= PROBE_EXIT_AFTER)
                or (probe and (ratio >= 1.10 or ratio <= 0.90))
            )
            if hit:
                self.last_exit_ratio[mint] = ratio
                out.append({
                    "side": "sell",
                    "mint": mint,
                    "token_amount": holding.token_amount,
                    "max_slippage_bps": SLIPPAGE_CAP,
                })
                if probe:
                    self.probing.discard(mint)
        return out

    def entries(self, state, batch, room):
        """Momentum buys first, then guardrail probes while they are due."""
        slot = batch["slot"]
        orders = []
        caps = state.hello["caps"]
        tx = state.tx_fee_lamports()
        free = state.free_cash_lamports()
        slots_left = caps["max_open_positions"] - state.committed_position_count()
        buying = {p.order["mint"] for p in state.pending.values()
                  if p.order["side"] == "buy"}

        def can_pay(amount):
            return (len(orders) < room and slots_left > 0
                    and free - amount - tx >= CASH_MIN)

        def buy(mint, amount):
            nonlocal free, slots_left
            orders.append({
                "side": "buy",
                "mint": mint,
                "quote_lamports": amount,
                "max_slippage_bps": SLIPPAGE_CAP,
            })
            self.cost[mint] = self.cost.get(mint, 0) + amount
            self.opened[mint] = slot
            free -= amount + tx
            slots_left -= 1

        # Coins that traded in this batch, in stream order, deduplicated.
        active = []
        seen = set()
        for e in batch["events"]:
            mint = e["mint"]
            if mint not in seen:
                seen.add(mint)
                active.append(mint)

        for mint in active:
            if mint in state.positions or mint in buying:
                continue
            last = self.closed_at.get(mint)
            # A coin sold at a profit gets re-bought without waiting:
            # winners that keep pumping are where the PnL lives.
            was_winner = self.last_exit_ratio.get(mint, 0.0) >= TAKE
            if last is not None and not was_winner and slot - last < REBUY_WAIT:
                continue
            if not self.hot(state, mint, slot):
                continue
            amount = min(STAKE, state.max_buy_lamports(mint))
            if amount < SOL // 100 or not can_pay(amount):
                continue
            buy(mint, amount)

        open_probes = sum(1 for m in self.probing if m in state.positions)
        if (self.trips + open_probes < PROBE_COUNT
                and slot - self.last_probe_slot >= PROBE_SPACING
                and state.committed_position_count()
                < caps["max_open_positions"] - 1):
            for mint in active:
                if mint in state.positions or mint in buying:
                    continue
                curve = state.curves.get(mint)
                if curve is None or curve.complete or curve.created_slot is None:
                    continue
                if slot - curve.created_slot > 20000:
                    continue
                rows = self.history.get(mint) or []
                buys = sum(1 for r in rows if r[1])
                if buys < PROBE_BUYS_MIN:
                    continue
                amount = min(PROBE_STAKE, state.max_buy_lamports(mint))
                if amount < SOL // 100 or not can_pay(amount):
                    continue
                buy(mint, amount)
                self.probing.add(mint)
                self.last_probe_slot = slot
                break
        return orders

    def on_batch(self, state, batch):
        self.record(state, batch)
        self.close_book(state)
        cap = state.hello["caps"]["max_orders_per_batch"]
        orders = self.exits(state, batch["slot"])
        room = cap - len(orders)
        if room > 0:
            orders.extend(self.entries(state, batch, room))
        return orders[:cap]


BOT = PnlBot()


def on_batch(state, batch):
    return BOT.on_batch(state, batch)


if __name__ == "__main__":
    makefun_bot.run(on_batch)
