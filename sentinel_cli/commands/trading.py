import re

from computer.mt5_control import MT5ControlError, mt5_control


def _handle_mt5_command(command):
    match = re.fullmatch(r"/mt5(?:\s+(.*))?", command.strip(), re.IGNORECASE)
    if not match:
        return None

    arguments = (match.group(1) or "").strip()
    if not arguments or arguments.casefold() == "help":
        return (
            "MT5 commands:\n"
            "/mt5 account\n"
            "/mt5 positions\n"
            "/mt5 buy <symbol> <lots> sl=<price> [tp=<price>]\n"
            "/mt5 sell <symbol> <lots> sl=<price> [tp=<price>]\n"
            "/mt5 modify-position <ticket> sl=<price> tp=<price-or-0>\n"
            "/mt5 cancel-order <pending-order-ticket>\n"
            "Each order-changing action requires typing CONFIRM TRADE."
        )

    try:
        if arguments.casefold() == "account":
            return mt5_control.account_summary()
        if arguments.casefold() == "positions":
            return mt5_control.positions_summary()

        parts = arguments.split()
        operation = parts[0].casefold()
        if operation in {"buy", "sell"} and len(parts) < 4:
            return "A stop loss is required. Use sl=<price>."
        if operation in {"buy", "sell"} and len(parts) in {4, 5}:
            symbol, volume = parts[1], parts[2]
            parameters = {}
            for item in parts[3:]:
                if "=" not in item:
                    return "Use sl=<price> and optional tp=<price>."
                key, value = item.split("=", 1)
                key = key.casefold()
                if key not in {"sl", "tp"} or key in parameters or not value:
                    return "Order parameters must be one sl=<price> and optional tp=<price>."
                parameters[key] = value
            if "sl" not in parameters:
                return "A stop loss is required. Use sl=<price>."
            return mt5_control.place_market_order(
                symbol,
                operation,
                volume,
                parameters["sl"],
                parameters.get("tp"),
            )

        if operation == "modify-position" and len(parts) == 4:
            if not parts[2].casefold().startswith("sl="):
                return "Specify both sl=<price> and tp=<price-or-0>."
            if not parts[3].casefold().startswith("tp="):
                return "Specify both sl=<price> and tp=<price-or-0>."
            return mt5_control.modify_position(
                parts[1],
                parts[2].split("=", 1)[1],
                parts[3].split("=", 1)[1],
            )

        if operation == "cancel-order" and len(parts) == 2:
            return mt5_control.cancel_pending_order(parts[1])

        return (
            "Unsupported MT5 action. Use /mt5 help. Deposits, withdrawals, "
            "and autonomous trading strategies are not supported."
        )
    except MT5ControlError as error:
        return f"MT5 action failed: {error}"
