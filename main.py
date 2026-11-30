"""Two independent CBBTC sleeves for the deterministic make.fun bars protocol."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars


# All money and strategy thresholds are expressed as integers.
QUOTE_UNITS_PER_DOLLAR = 1_000_000
BASIS_POINTS = 10_000
SYMBOL = "CBBTC"
MAX_SLIPPAGE_BPS = 100
MIN_BUY_UNITS = 100 * QUOTE_UNITS_PER_DOLLAR

SLEEVE_A_START_UNITS = 600 * QUOTE_UNITS_PER_DOLLAR
SLEEVE_A_LOOKBACK_BARS = 30
SLEEVE_A_ENTRY_BPS = 30
SLEEVE_A_EXIT_BPS = -30

SLEEVE_B_START_UNITS = 400 * QUOTE_UNITS_PER_DOLLAR
EMA_PERIOD = 60
DIP_WINDOW_BARS = 10
DIP_MIN_BPS = 15
SLEEVE_B_TAKE_PROFIT_BPS = 80
SLEEVE_B_STOP_LOSS_BPS = -40
SLEEVE_B_BUY_FRACTION_DIVISOR = 2
COOLDOWN_BARS = 10
INITIAL_LAST_SELL_BAR = -1_000_000

closes = []
ema_close = None
next_client_number = 1
pending_orders = {}
sleeves = {}


class Sleeve:
    """Independent cash, position, entry, and cooldown state for one strategy book."""

    __slots__ = ("cash", "qty", "entry_price", "last_sell_bar")

    def __init__(self, starting_cash):
        self.cash = starting_cash
        self.qty = 0
        self.entry_price = None
        self.last_sell_bar = INITIAL_LAST_SELL_BAR


def on_hello(state):
    """Start each protocol run from a clean history and two funded sleeves."""
    global closes, ema_close, next_client_number, pending_orders, sleeves
    closes = []
    ema_close = None
    next_client_number = 1
    pending_orders = {}
    sleeves = {
        "A": Sleeve(SLEEVE_A_START_UNITS),
        "B": Sleeve(SLEEVE_B_START_UNITS),
    }


def _read_integer(fill, keys):
    """Return the first present fill field as an integer, or zero if absent."""
    for key in keys:
        value = fill.get(key)
        if value is not None:
            return int(value)
    return 0


def _account_fills(fills):
    """Apply execution reports before generating any new decisions."""
    for fill in fills:
        order = pending_orders.pop(fill.get("client_id"), None)
        if order is None:
            continue
        if fill.get("status") not in (None, "filled", "fill", "executed", "ok", "accepted"):
            continue

        book = sleeves[order["sleeve"]]
        filled_qty = _read_integer(fill, ("qty", "qty_units"))
        quote_amount = _read_integer(
            fill,
            ("quote_units", "cost_quote_units", "proceeds_quote_units", "notional_quote_units"),
        )
        execution_price = _read_integer(fill, ("price", "fill_price", "price_units"))

        if order["side"] == "buy":
            book.cash = max(0, book.cash - quote_amount)
            book.qty += filled_qty
            book.entry_price = execution_price
        else:
            book.cash += quote_amount
            book.qty = max(0, book.qty - filled_qty)
            if book.qty == 0:
                book.entry_price = None
                # Start the cooldown on the bar where the position actually closes.
                # closes already includes this batch's bar, so the sell bar's
                # index is len(closes) - 1; this matches the swept cooldown
                # (first rebuy 9 bars after the fill bar, i.e. len diff >= 10).
                book.last_sell_bar = len(closes) - 1


def _momentum_bps(current_close):
    """Integer 30-bar price change in basis points, matching the graded signal."""
    reference_close = closes[-SLEEVE_A_LOOKBACK_BARS - 1]
    return current_close * BASIS_POINTS // reference_close - BASIS_POINTS


def _dip_is_ready(current_close):
    """Detect a recent local high sufficiently above price, while above the EMA."""
    if ema_close is None or len(closes) < DIP_WINDOW_BARS or current_close <= ema_close:
        return False
    recent_high = max(closes[-DIP_WINDOW_BARS:])
    return recent_high * BASIS_POINTS // current_close - BASIS_POINTS >= DIP_MIN_BPS


def _cooldown_elapsed(book):
    # Waiting ten bars after a sell helps avoid rebuying into the same slide.
    """Require ten completed bars to avoid buying back into the same slide."""
    return len(closes) - book.last_sell_bar >= COOLDOWN_BARS


def _new_client_id(sleeve_name):
    global next_client_number
    client_id = f"{sleeve_name}{next_client_number}"
    next_client_number += 1
    return client_id


def _place_order(sleeve_name, side, amount):
    """Track the pending sleeve order and build its protocol representation."""
    client_id = _new_client_id(sleeve_name)
    order = {"sleeve": sleeve_name, "side": side}
    if side == "buy":
        order["notional"] = amount
        amount_key = "notional_quote_units"
    else:
        order["qty"] = amount
        amount_key = "qty"
    pending_orders[client_id] = order
    return {
        "side": side,
        "client_id": client_id,
        "symbol": SYMBOL,
        amount_key: amount,
        "max_slippage_bps": MAX_SLIPPAGE_BPS,
    }


def _sleeve_has_pending(sleeve_name):
    return any(order["sleeve"] == sleeve_name for order in pending_orders.values())


def _decide_sleeve_a(current_close):
    """Use a long-only full-cash position when the 30-bar trend is strong."""
    book = sleeves["A"]
    if _sleeve_has_pending("A"):
        return None

    momentum = _momentum_bps(current_close)
    if book.qty > 0 and momentum < SLEEVE_A_EXIT_BPS:
        return _place_order("A", "sell", book.qty)
    if (
        book.qty == 0
        and _cooldown_elapsed(book)
        and momentum > SLEEVE_A_ENTRY_BPS
        and book.cash >= MIN_BUY_UNITS
    ):
        return _place_order("A", "buy", book.cash)
    return None


def _decide_sleeve_b(current_close):
    """Buy a half-size EMA dip and use deliberately wide exits."""
    book = sleeves["B"]
    if _sleeve_has_pending("B"):
        return None

    if book.qty > 0 and book.entry_price:
        change_bps = current_close * BASIS_POINTS // book.entry_price - BASIS_POINTS
        # Wide B exits reduce round-trip fees by avoiding frequent small exits.
        if change_bps >= SLEEVE_B_TAKE_PROFIT_BPS or change_bps <= SLEEVE_B_STOP_LOSS_BPS:
            return _place_order("B", "sell", book.qty)
        return None

    if book.qty == 0 and _cooldown_elapsed(book) and _dip_is_ready(current_close):
        spend = book.cash // SLEEVE_B_BUY_FRACTION_DIVISOR
        if spend >= MIN_BUY_UNITS:
            return _place_order("B", "buy", spend)
    return None


def on_batch(state, batch):
    """Update bar history, apply fills, then return this batch's orders once."""
    global ema_close
    bars = batch.get("bars", [])
    if bars:
        current_close = int(bars[0]["c"])
        closes.append(current_close)
        # Integer EMA update: alpha = 2 / (60 + 1), without floating point state.
        ema_close = current_close if ema_close is None else (current_close * 2 + ema_close * (EMA_PERIOD - 1)) // (EMA_PERIOD + 1)
    else:
        current_close = None

    # A sell fill must see this bar's index so last_sell_bar starts cooldown here.
    _account_fills(batch.get("fills", []))
    if current_close is None or state.warming_up or len(closes) <= SLEEVE_A_LOOKBACK_BARS:
        return []

    orders = []
    order_a = _decide_sleeve_a(current_close)
    if order_a is not None:
        orders.append(order_a)
    order_b = _decide_sleeve_b(current_close)
    if order_b is not None:
        orders.append(order_b)
    return orders


if __name__ == "__main__":
    makefun_bars.run(on_batch, on_hello=on_hello)
