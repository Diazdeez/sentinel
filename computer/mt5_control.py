import os
import json
from contextlib import contextmanager
from decimal import Decimal, InvalidOperation

import MetaTrader5 as mt5

from security.permissions import permissions


class MT5ControlError(RuntimeError):
    pass


class MT5Control:
    DEVIATION_POINTS = 20
    MAGIC_NUMBER = 8634101

    def __init__(self, module=None, permission_manager=None):
        self.module = mt5 if module is None else module
        self.permissions = permissions if permission_manager is None else permission_manager

    @contextmanager
    def _connection(self, require_trading=False):
        terminal_path = os.environ.get("ADVANCEDAI_MT5_PATH", "").strip()
        initialized = (
            self.module.initialize(path=terminal_path)
            if terminal_path
            else self.module.initialize()
        )
        if not initialized:
            raise MT5ControlError(
                f"Could not connect to MetaTrader 5: {self.module.last_error()}"
            )
        try:
            account = self.module.account_info()
            terminal = self.module.terminal_info()
            if account is None or terminal is None:
                raise MT5ControlError(
                    f"MetaTrader 5 has no active account: {self.module.last_error()}"
                )
            if require_trading and (
                not getattr(account, "trade_allowed", False)
                or not getattr(terminal, "trade_allowed", False)
                or getattr(terminal, "tradeapi_disabled", False)
            ):
                raise MT5ControlError(
                    "Trading is disabled by the terminal or account settings."
                )
            yield account, terminal
        finally:
            self.module.shutdown()

    @staticmethod
    def _number(value, name, allow_zero=False):
        try:
            result = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as error:
            raise MT5ControlError(f"{name} must be a valid number.") from error
        if not result.is_finite() or result < 0 or (result == 0 and not allow_zero):
            qualifier = "non-negative" if allow_zero else "greater than zero"
            raise MT5ControlError(f"{name} must be {qualifier}.")
        return result

    def account_summary(self):
        with self._connection() as (account, terminal):
            mode = {
                getattr(self.module, "ACCOUNT_TRADE_MODE_DEMO", 0): "Demo",
                getattr(self.module, "ACCOUNT_TRADE_MODE_CONTEST", 1): "Contest",
                getattr(self.module, "ACCOUNT_TRADE_MODE_REAL", 2): "Real",
            }.get(getattr(account, "trade_mode", None), "Unknown")
            login = str(getattr(account, "login", ""))
            masked_login = f"****{login[-4:]}" if login else "Unavailable"
            return (
                "MT5 ACCOUNT STATUS\n"
                f"Account: {masked_login}\n"
                f"Server: {getattr(account, 'server', 'Unknown')}\n"
                f"Mode: {mode}\n"
                f"Currency: {getattr(account, 'currency', 'Unknown')}\n"
                f"Balance: {getattr(account, 'balance', 0):,.2f}\n"
                f"Equity: {getattr(account, 'equity', 0):,.2f}\n"
                f"Terminal connected: {bool(getattr(terminal, 'connected', False))}\n"
                f"Trading allowed: {bool(getattr(account, 'trade_allowed', False) and getattr(terminal, 'trade_allowed', False))}"
            )

    @staticmethod
    def _position_snapshot(positions):
            return tuple(sorted(
                (
                    item.ticket,
                    item.symbol,
                    item.type,
                    item.volume,
                    item.price_open,
                    item.sl,
                    item.tp,
                )
                for item in positions
            ))

    def positions_summary(self):
        with self._connection() as _:
            positions = self.module.positions_get()
            if positions is None:
                raise MT5ControlError(
                    f"Could not read MT5 positions: {self.module.last_error()}"
                )
            if not positions:
                return "No open MT5 positions."
            return "OPEN MT5 POSITIONS\n" + "\n".join(
                (
                    f"Ticket {item.ticket}: {item.symbol} "
                    f"{'BUY' if item.type == self.module.POSITION_TYPE_BUY else 'SELL'} "
                    f"{item.volume} lots; open {item.price_open}; "
                    f"SL {item.sl}; TP {item.tp}; P/L {item.profit}"
                )
                for item in positions[:100]
            )

    def _symbol_and_tick(self, symbol):
        if not isinstance(symbol, str) or not symbol.strip():
            raise MT5ControlError("A trading symbol is required.")
        symbol = symbol.strip()
        info = self.module.symbol_info(symbol)
        if info is None:
            raise MT5ControlError(f"Unknown MT5 symbol: {symbol}")
        if getattr(info, "trade_mode", None) == getattr(
            self.module, "SYMBOL_TRADE_MODE_DISABLED", object()
        ):
            raise MT5ControlError(f"Trading is disabled for {symbol}.")
        if (
            not getattr(info, "visible", True)
            and not self.module.symbol_select(symbol, True)
        ):
            raise MT5ControlError(
                f"Could not make {symbol} available in Market Watch: "
                f"{self.module.last_error()}"
            )
        tick = self.module.symbol_info_tick(symbol)
        if tick is None:
            raise MT5ControlError(
                f"Could not read a current quote for {symbol}: "
                f"{self.module.last_error()}"
            )
        return info, tick

    def _validate_volume(self, info, volume):
        amount = self._number(volume, "Volume")
        minimum = self._number(info.volume_min, "Minimum volume")
        maximum = self._number(info.volume_max, "Maximum volume")
        step = self._number(info.volume_step, "Volume step")
        if amount < minimum or amount > maximum:
            raise MT5ControlError(
                f"Volume must be between {minimum} and {maximum} lots for this symbol."
            )
        if (amount - minimum) % step != 0:
            raise MT5ControlError(f"Volume must follow the broker step of {step} lots.")
        return float(amount)

    @staticmethod
    def _account_identity(account):
        if account is None:
            return None
        return (
            getattr(account, "login", None),
            getattr(account, "server", None),
            getattr(account, "trade_mode", None),
        )

    def _filling_mode(self, info):
        mode = getattr(info, "filling_mode", 0)
        if mode & getattr(self.module, "SYMBOL_FILLING_IOC", 2):
            return self.module.ORDER_FILLING_IOC
        if mode & getattr(self.module, "SYMBOL_FILLING_FOK", 1):
            return self.module.ORDER_FILLING_FOK
        return self.module.ORDER_FILLING_RETURN

    def _trade_result(self, result, operation):
        if result is None:
            raise MT5ControlError(f"{operation} failed: MetaTrader returned no result.")
        returncode = getattr(result, "retcode", None)
        if returncode not in {
            getattr(self.module, "TRADE_RETCODE_DONE", 10009),
            getattr(self.module, "TRADE_RETCODE_PLACED", 10008),
            getattr(self.module, "TRADE_RETCODE_DONE_PARTIAL", 10010),
        }:
            raise MT5ControlError(
                f"{operation} was not accepted (code {returncode}): "
                f"{getattr(result, 'comment', 'No broker message')}"
            )
        return result

    def _check(self, request, operation):
        result = self.module.order_check(request)
        if result is None:
            raise MT5ControlError(
                f"{operation} could not be checked: {self.module.last_error()}"
            )
        if getattr(result, "retcode", None) != 0:
            raise MT5ControlError(
                f"{operation} failed the broker pre-check "
                f"(code {result.retcode}): {getattr(result, 'comment', '')}"
            )

    def _confirm(self, action, details):
        return self.permissions.confirm_plan({
            "goal": action,
            "steps": [{
                "action": action,
                "target": json.dumps(details),
            }],
        })

    def place_market_order(
        self,
        symbol,
        side,
        volume,
        stop_loss,
        take_profit=None,
    ):
        symbol = symbol.strip() if isinstance(symbol, str) else symbol
        side = str(side).casefold().strip()
        if side not in {"buy", "sell"}:
            raise MT5ControlError("Order side must be buy or sell.")
        volume_decimal = self._number(volume, "Volume")
        sl_decimal = self._number(stop_loss, "Stop loss")
        tp_decimal = (
            None if take_profit in (None, "", "none")
            else self._number(take_profit, "Take profit")
        )

        with self._connection(require_trading=True) as (account, _):
            account_identity = self._account_identity(account)
            info, tick = self._symbol_and_tick(symbol)
            volume_float = self._validate_volume(info, volume_decimal)
            side_type = (
                self.module.ORDER_TYPE_BUY
                if side == "buy"
                else self.module.ORDER_TYPE_SELL
            )
            existing_positions = self.module.positions_get(symbol=symbol)
            if existing_positions is None:
                raise MT5ControlError(
                    f"Could not inspect existing {symbol} exposure: "
                    f"{self.module.last_error()}"
                )
            opposite_type = (
                self.module.POSITION_TYPE_SELL
                if side == "buy"
                else self.module.POSITION_TYPE_BUY
            )
            if any(item.type == opposite_type for item in existing_positions):
                raise MT5ControlError(
                    f"An opposite {symbol} position already exists. "
                    "This command will not offset, close, or reverse it."
                )
            existing_volume = sum(
                Decimal(str(item.volume))
                for item in existing_positions
            )
            price = Decimal(str(tick.ask if side == "buy" else tick.bid))
            bid = Decimal(str(tick.bid))
            ask = Decimal(str(tick.ask))
            sl = float(sl_decimal)
            tp = float(tp_decimal) if tp_decimal is not None else 0.0
            if (side == "buy" and Decimal(str(sl)) >= bid) or (
                side == "sell" and Decimal(str(sl)) <= ask
            ):
                raise MT5ControlError(
                    "Stop loss must be below the current bid for a buy or "
                    "above the current ask for a sell."
                )
            if tp_decimal is not None and (
                (side == "buy" and tp_decimal <= ask)
                or (side == "sell" and tp_decimal >= bid)
            ):
                raise MT5ControlError(
                    "Take profit must be above the current ask for a buy or "
                    "below the current bid for a sell."
                )

            estimated_loss = self.module.order_calc_profit(
                side_type,
                symbol,
                volume_float,
                float(price),
                sl,
            )
            estimated_margin = self.module.order_calc_margin(
                side_type,
                symbol,
                volume_float,
                float(price),
            )
            request = {
                "action": self.module.TRADE_ACTION_DEAL,
                "symbol": symbol.strip(),
                "volume": volume_float,
                "type": side_type,
                "price": float(price),
                "sl": sl,
                "tp": tp,
                "deviation": self.DEVIATION_POINTS,
                "magic": self.MAGIC_NUMBER,
                "comment": "Sentinel user-authorized order",
                "type_filling": self._filling_mode(info),
            }
            self._check(request, "Market order")
            details = {
                "symbol": symbol.strip(),
                "side": side.upper(),
                "volume": volume_float,
                "price": str(price),
                "stop_loss": sl,
                "take_profit": tp,
                "estimated_loss_at_stop": (
                    round(max(-float(estimated_loss), 0.0), 2)
                    if estimated_loss is not None else None
                ),
                "estimated_margin": (
                    round(float(estimated_margin), 2)
                    if estimated_margin is not None else None
                ),
                "existing_same_side_volume": str(existing_volume),
                "projected_same_side_volume": str(
                    existing_volume + volume_decimal
                ),
                "currency": getattr(account, "currency", "Unknown"),
                "account_mode": {
                    getattr(self.module, "ACCOUNT_TRADE_MODE_DEMO", 0): "Demo",
                    getattr(self.module, "ACCOUNT_TRADE_MODE_CONTEST", 1): "Contest",
                    getattr(self.module, "ACCOUNT_TRADE_MODE_REAL", 2): "Real",
                }.get(getattr(account, "trade_mode", None), "Unknown"),
            }
            if not self._confirm("mt5_place_order", details):
                return "Order cancelled. Nothing was sent to the broker."

            current_account = self.module.account_info()
            current_terminal = self.module.terminal_info()
            current_tick = self.module.symbol_info_tick(symbol.strip())
            current_positions = self.module.positions_get(symbol=symbol.strip())
            if (
                self._account_identity(current_account) != account_identity
                or current_terminal is None
                or not getattr(current_account, "trade_allowed", False)
                or not getattr(current_terminal, "trade_allowed", False)
                or getattr(current_terminal, "tradeapi_disabled", False)
                or current_tick is None
                or current_positions is None
                or self._position_snapshot(current_positions)
                != self._position_snapshot(existing_positions)
            ):
                raise MT5ControlError(
                    "The MT5 account changed, the quote moved, existing positions "
                    "changed, or trading was disabled. "
                    "No order was sent."
                )
            current_price = Decimal(str(
                current_tick.ask if side == "buy" else current_tick.bid
            ))
            current_bid = Decimal(str(current_tick.bid))
            current_ask = Decimal(str(current_tick.ask))
            if (side == "buy" and sl_decimal >= current_bid) or (
                side == "sell" and sl_decimal <= current_ask
            ):
                raise MT5ControlError(
                    "The market moved past the approved stop loss. No order was sent."
                )
            if tp_decimal is not None and (
                (side == "buy" and tp_decimal <= current_ask)
                or (side == "sell" and tp_decimal >= current_bid)
            ):
                raise MT5ControlError(
                    "The market moved past the approved take profit. No order was sent."
                )
            point = Decimal(str(info.point))
            if abs(current_price - price) > point * self.DEVIATION_POINTS:
                raise MT5ControlError(
                    "The price moved beyond the approved deviation. "
                    "No order was sent; request a fresh quote and approve again."
                )
            request["price"] = float(current_price)
            self._check(request, "Market order")
            result = self._trade_result(
                self.module.order_send(request),
                "Market order",
            )
            return (
                f"MT5 order result: {side.upper()} {volume_float} "
                f"{symbol.strip()} at {getattr(result, 'price', current_price)}; "
                f"ticket {getattr(result, 'order', 'unknown')}; "
                f"broker code {result.retcode}."
            )

    def modify_position(self, ticket, stop_loss, take_profit):
        try:
            ticket = int(ticket)
        except (TypeError, ValueError) as error:
            raise MT5ControlError("Position ticket must be an integer.") from error
        if ticket <= 0:
            raise MT5ControlError("Position ticket must be positive.")
        sl = self._number(stop_loss, "Stop loss")
        tp = self._number(take_profit, "Take profit", allow_zero=True)

        with self._connection(require_trading=True) as (account, _):
            account_identity = self._account_identity(account)
            positions = self.module.positions_get(ticket=ticket)
            if not positions:
                raise MT5ControlError(f"Open position {ticket} was not found.")
            position = positions[0]
            info, tick = self._symbol_and_tick(position.symbol)
            is_buy = position.type == self.module.POSITION_TYPE_BUY
            bid = Decimal(str(tick.bid))
            ask = Decimal(str(tick.ask))
            if (is_buy and sl >= bid) or (not is_buy and sl <= ask):
                raise MT5ControlError(
                    "Stop loss must remain below a buy position or above a sell position."
                )
            if tp and ((is_buy and tp <= ask) or (not is_buy and tp >= bid)):
                raise MT5ControlError(
                    "Take profit must remain above a buy position or below a sell position."
                )
            request = {
                "action": self.module.TRADE_ACTION_SLTP,
                "position": ticket,
                "symbol": position.symbol,
                "sl": float(sl),
                "tp": float(tp),
            }
            self._check(request, "Position protection update")
            if not self._confirm("mt5_modify_position", {
                "ticket": ticket,
                "symbol": position.symbol,
                "side": "BUY" if is_buy else "SELL",
                "volume": position.volume,
                "old_stop_loss": position.sl,
                "old_take_profit": position.tp,
                "new_stop_loss": float(sl),
                "new_take_profit": float(tp),
            }):
                return "Position update cancelled. Nothing was sent to the broker."
            current_positions = self.module.positions_get(ticket=ticket)
            current_account = self.module.account_info()
            current_terminal = self.module.terminal_info()
            if (
                self._account_identity(current_account) != account_identity
                or current_terminal is None
                or not getattr(current_account, "trade_allowed", False)
                or not getattr(current_terminal, "trade_allowed", False)
                or getattr(current_terminal, "tradeapi_disabled", False)
                or not current_positions
                or (
                    current_positions[0].symbol != position.symbol
                    or current_positions[0].type != position.type
                    or current_positions[0].volume != position.volume
                    or current_positions[0].price_open != position.price_open
                    or current_positions[0].sl != position.sl
                    or current_positions[0].tp != position.tp
                )
            ):
                raise MT5ControlError(
                    "The MT5 account or position changed after approval. "
                    "No update was sent."
                )
            _, current_tick = self._symbol_and_tick(position.symbol)
            current_bid = Decimal(str(current_tick.bid))
            current_ask = Decimal(str(current_tick.ask))
            if (is_buy and sl >= current_bid) or (
                not is_buy and sl <= current_ask
            ):
                raise MT5ControlError(
                    "The market moved past the approved stop loss. No update was sent."
                )
            if tp and (
                (is_buy and tp <= current_ask)
                or (not is_buy and tp >= current_bid)
            ):
                raise MT5ControlError(
                    "The market moved past the approved take profit. No update was sent."
                )
            self._check(request, "Position protection update")
            result = self._trade_result(
                self.module.order_send(request),
                "Position protection update",
            )
            return f"Position {ticket} protection update accepted (code {result.retcode})."

    def cancel_pending_order(self, ticket):
        try:
            ticket = int(ticket)
        except (TypeError, ValueError) as error:
            raise MT5ControlError("Order ticket must be an integer.") from error
        if ticket <= 0:
            raise MT5ControlError("Order ticket must be positive.")

        pending_types = {
            getattr(self.module, name)
            for name in (
                "ORDER_TYPE_BUY_LIMIT", "ORDER_TYPE_SELL_LIMIT",
                "ORDER_TYPE_BUY_STOP", "ORDER_TYPE_SELL_STOP",
                "ORDER_TYPE_BUY_STOP_LIMIT", "ORDER_TYPE_SELL_STOP_LIMIT",
            )
            if hasattr(self.module, name)
        }
        with self._connection(require_trading=True) as (account, _):
            account_identity = self._account_identity(account)
            orders = self.module.orders_get(ticket=ticket)
            if not orders:
                raise MT5ControlError(f"Pending order {ticket} was not found.")
            order = orders[0]
            if order.type not in pending_types:
                raise MT5ControlError(
                    f"Order {ticket} is not a pending order; it cannot be cancelled by this action."
                )
            request = {
                "action": self.module.TRADE_ACTION_REMOVE,
                "order": ticket,
            }
            self._check(request, "Pending order cancellation")
            if not self._confirm("mt5_cancel_order", {
                "ticket": ticket,
                "symbol": order.symbol,
                "type": order.type,
                "volume": order.volume_current,
                "price": order.price_open,
            }):
                return "Pending-order cancellation cancelled. Nothing was sent to the broker."
            current_orders = self.module.orders_get(ticket=ticket)
            current_account = self.module.account_info()
            current_terminal = self.module.terminal_info()
            if (
                self._account_identity(current_account) != account_identity
                or current_terminal is None
                or not getattr(current_account, "trade_allowed", False)
                or not getattr(current_terminal, "trade_allowed", False)
                or getattr(current_terminal, "tradeapi_disabled", False)
                or not current_orders
                or (
                current_orders[0].symbol != order.symbol
                or current_orders[0].type != order.type
                or current_orders[0].volume_current != order.volume_current
                or current_orders[0].price_open != order.price_open
                )
            ):
                raise MT5ControlError(
                    "The MT5 account or pending order changed after approval. "
                    "Nothing was sent to the broker."
                )
            self._check(request, "Pending order cancellation")
            result = self._trade_result(
                self.module.order_send(request),
                "Pending order cancellation",
            )
            return f"Pending order {ticket} cancellation accepted (code {result.retcode})."


mt5_control = MT5Control()
