"""
IBKR Broker Adapter — concrete BrokerAdapter implementation for Interactive Brokers.
Uses ib_insync for IB Gateway / TWS API connectivity.
v1 futures broker. All execution flows through this adapter.

Handles:
- Account queries
- Position snapshots
- Order submission (market, limit, stop, bracket)
- Order cancel/modify
- Fill events via callbacks
- Reconnection with exponential backoff
- stale_ack detection and escalation
"""

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Callable, Optional

from ib_insync import (
    IB,
    Contract,
    Future,
    LimitOrder,
    MarketOrder,
    Order,
    StopOrder,
    Trade,
    util,
)

from engine.broker.adapter import BrokerAdapter

logger = logging.getLogger(__name__)


def _build_futures_contract(
    symbol_root: str,
    concrete_symbol: Optional[str] = None,
    exchange: str = "CME",
) -> Future:
    """
    Build an ib_insync Future contract object.
    If concrete_symbol is provided (e.g., 'MESH5'), parse it.
    Otherwise use the root for continuous front-month resolution.
    """
    if concrete_symbol:
        # Concrete symbol like MESH5 -> localSymbol
        return Future(localSymbol=concrete_symbol, exchange=exchange)
    # Root symbol — IB will resolve to front month
    return Future(symbol=symbol_root, exchange=exchange)


class IBKRBrokerAdapter(BrokerAdapter):
    """
    Interactive Brokers adapter using ib_insync.
    Connects to IB Gateway via socket API.
    """

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 4002,
        client_id: int = 1,
        paper: bool = True,
        ack_timeout_ms: int = 5000,
        reconcile_timeout_ms: int = 15000,
    ):
        self.host = host
        self.port = port
        self.client_id = client_id
        self.paper = paper
        self.ack_timeout_ms = ack_timeout_ms
        self.reconcile_timeout_ms = reconcile_timeout_ms

        self.ib = IB()
        self._connected = False
        self._handlers_attached = False
        self._reconnect_task: Optional[asyncio.Task] = None

        # Callbacks
        self._on_fill: Optional[Callable] = None
        self._on_order_status: Optional[Callable] = None
        self._on_error: Optional[Callable] = None
        self._on_disconnect: Optional[Callable] = None

    # ── Connection ──────────────────────────────────────────────

    async def connect(self) -> bool:
        """Connect to IB Gateway."""
        try:
            await self.ib.connectAsync(
                host=self.host,
                port=self.port,
                clientId=self.client_id,
                readonly=False,
            )
            self._connected = True

            # Wire up event handlers (only once — survives reconnects)
            if not self._handlers_attached:
                self.ib.execDetailsEvent += self._handle_exec_details
                self.ib.orderStatusEvent += self._handle_order_status
                self.ib.errorEvent += self._handle_error
                self.ib.disconnectedEvent += self._handle_disconnect
                self._handlers_attached = True

            logger.info(
                "IBKR connected: host=%s port=%d client_id=%d paper=%s",
                self.host, self.port, self.client_id, self.paper,
            )
            return True

        except Exception as e:
            logger.error("IBKR connection failed: %s", e)
            self._connected = False
            return False

    async def disconnect(self) -> None:
        """Disconnect from IB Gateway."""
        if self._reconnect_task:
            self._reconnect_task.cancel()
        self.ib.disconnect()
        self._connected = False
        logger.info("IBKR disconnected")

    @property
    def is_connected(self) -> bool:
        return self._connected and self.ib.isConnected()

    # ── Callbacks ───────────────────────────────────────────────

    def on_fill(self, callback: Callable) -> None:
        self._on_fill = callback

    def on_order_status(self, callback: Callable) -> None:
        self._on_order_status = callback

    def on_error(self, callback: Callable) -> None:
        self._on_error = callback

    def on_disconnect(self, callback: Callable) -> None:
        self._on_disconnect = callback

    # ── Account ─────────────────────────────────────────────────

    async def get_account(self) -> dict:
        """Get account summary."""
        if not self.is_connected:
            raise ConnectionError("Not connected to IBKR")

        account_values = self.ib.accountSummary()
        result = {}
        for av in account_values:
            if av.tag in (
                "NetLiquidation", "TotalCashValue", "BuyingPower",
                "AvailableFunds", "MaintMarginReq", "ExcessLiquidity",
                "UnrealizedPnL", "RealizedPnL",
            ):
                result[av.tag] = av.value

        return {
            "equity": result.get("NetLiquidation", "0"),
            "cash": result.get("TotalCashValue", "0"),
            "buying_power": result.get("BuyingPower", "0"),
            "available_funds": result.get("AvailableFunds", "0"),
            "margin_required": result.get("MaintMarginReq", "0"),
            "excess_liquidity": result.get("ExcessLiquidity", "0"),
            "unrealized_pnl": result.get("UnrealizedPnL", "0"),
            "realized_pnl": result.get("RealizedPnL", "0"),
            "status": "active",
        }

    # ── Positions ───────────────────────────────────────────────

    async def get_open_positions(self) -> list[dict]:
        """Get all open positions from IBKR."""
        if not self.is_connected:
            raise ConnectionError("Not connected to IBKR")

        positions = self.ib.positions()
        result = []
        for pos in positions:
            contract = pos.contract
            result.append({
                "symbol": contract.localSymbol or contract.symbol,
                "instrument_root": contract.symbol,
                "exchange": contract.exchange,
                "qty": pos.position,
                "side": "long" if pos.position > 0 else "short",
                "avg_cost": pos.avgCost,
                "market_value": pos.marketValue if hasattr(pos, "marketValue") else None,
                "unrealized_pnl": pos.unrealizedPNL if hasattr(pos, "unrealizedPNL") else None,
            })
        return result

    # ── Orders ──────────────────────────────────────────────────

    async def submit_order(
        self,
        contract_symbol: str,
        qty: int,
        side: str,
        order_type: str,
        client_order_id: str,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
        exchange: str = "CME",
    ) -> dict:
        """Submit a single order to IBKR."""
        if not self.is_connected:
            raise ConnectionError("Not connected to IBKR")

        contract = _build_futures_contract(
            symbol_root=None, concrete_symbol=contract_symbol, exchange=exchange,
        )
        # Qualify the contract with IBKR
        qualified = await self.ib.qualifyContractsAsync(contract)
        if not qualified:
            raise ValueError(f"Could not qualify contract: {contract_symbol}")
        contract = qualified[0]

        # Determine action
        action = "BUY" if side.lower() == "long" else "SELL"
        abs_qty = abs(qty)

        # Build order
        if order_type == "market":
            order = MarketOrder(action, abs_qty)
        elif order_type == "limit":
            if price is None:
                raise ValueError("Limit order requires price")
            order = LimitOrder(action, abs_qty, price)
        elif order_type == "stop_market":
            if stop_price is None:
                raise ValueError("Stop market order requires stop_price")
            order = StopOrder(action, abs_qty, stop_price)
        else:
            raise ValueError(f"Unsupported order_type: {order_type}")

        # Set client order ID for idempotency
        order.orderRef = client_order_id

        # Submit
        trade = self.ib.placeOrder(contract, order)

        # Wait for acknowledgement with stale_ack timeout
        ack_status = await self._wait_for_ack(trade)

        return {
            "broker_order_id": str(trade.order.orderId),
            "client_order_id": client_order_id,
            "symbol": contract_symbol,
            "status": ack_status,
            "submitted_at": datetime.now(timezone.utc).isoformat(),
        }

    async def submit_bracket_order(
        self,
        contract_symbol: str,
        qty: int,
        side: str,
        entry_type: str,
        entry_price: Optional[float],
        stop_price: float,
        target_price: float,
        client_order_id: str,
        exchange: str = "CME",
    ) -> dict:
        """Submit a bracket order: entry + stop + target as OCO group."""
        if not self.is_connected:
            raise ConnectionError("Not connected to IBKR")

        contract = _build_futures_contract(
            symbol_root=None, concrete_symbol=contract_symbol, exchange=exchange,
        )
        qualified = await self.ib.qualifyContractsAsync(contract)
        if not qualified:
            raise ValueError(f"Could not qualify contract: {contract_symbol}")
        contract = qualified[0]

        action = "BUY" if side.lower() == "long" else "SELL"
        abs_qty = abs(qty)

        # Use IB bracket order helper
        bracket = self.ib.bracketOrder(
            action=action,
            quantity=abs_qty,
            limitPrice=entry_price if entry_type == "limit" else 0,
            takeProfitPrice=target_price,
            stopLossPrice=stop_price,
        )

        # If entry is market, convert parent to market order
        parent_order = bracket[0]
        if entry_type == "market":
            parent_order.orderType = "MKT"
            parent_order.lmtPrice = 0

        # Set orderRef lineage on all bracket members
        parent_order.orderRef = client_order_id
        if len(bracket) > 1:
            bracket[1].orderRef = f"{client_order_id}:tp"
        if len(bracket) > 2:
            bracket[2].orderRef = f"{client_order_id}:sl"

        # Submit all three orders
        trades = []
        for order in bracket:
            trade = self.ib.placeOrder(contract, order)
            trades.append(trade)

        parent_trade = trades[0]
        ack_status = await self._wait_for_ack(parent_trade)

        return {
            "broker_order_id": str(parent_trade.order.orderId),
            "client_order_id": client_order_id,
            "symbol": contract_symbol,
            "status": ack_status,
            "bracket": {
                "parent_id": str(trades[0].order.orderId),
                "target_id": str(trades[1].order.orderId),
                "stop_id": str(trades[2].order.orderId),
            },
            "submitted_at": datetime.now(timezone.utc).isoformat(),
        }

    async def cancel_order(self, broker_order_id: str) -> dict:
        """Cancel an order by broker order ID."""
        if not self.is_connected:
            raise ConnectionError("Not connected to IBKR")

        # Find the trade by order ID
        for trade in self.ib.openTrades():
            if str(trade.order.orderId) == broker_order_id:
                self.ib.cancelOrder(trade.order)
                return {
                    "broker_order_id": broker_order_id,
                    "status": "cancel_requested",
                }

        return {
            "broker_order_id": broker_order_id,
            "status": "not_found",
        }

    async def modify_order(
        self,
        broker_order_id: str,
        new_qty: Optional[int] = None,
        new_price: Optional[float] = None,
        new_stop_price: Optional[float] = None,
    ) -> dict:
        """Modify an existing order (qty, price, or stop price)."""
        if not self.is_connected:
            raise ConnectionError("Not connected to IBKR")

        for trade in self.ib.openTrades():
            if str(trade.order.orderId) == broker_order_id:
                order = trade.order
                if new_qty is not None:
                    order.totalQuantity = abs(new_qty)
                if new_price is not None:
                    order.lmtPrice = new_price
                if new_stop_price is not None:
                    order.auxPrice = new_stop_price
                self.ib.placeOrder(trade.contract, order)
                return {
                    "broker_order_id": broker_order_id,
                    "status": "modify_submitted",
                }

        return {"broker_order_id": broker_order_id, "status": "not_found"}

    async def get_order_status(self, broker_order_id: str) -> dict:
        """Get current status of an order."""
        for trade in self.ib.trades():
            if str(trade.order.orderId) == broker_order_id:
                return self._normalize_trade_status(trade)

        return {"broker_order_id": broker_order_id, "status": "not_found"}

    async def get_open_orders(self) -> list[dict]:
        """Get all open/pending orders."""
        return [
            self._normalize_trade_status(trade)
            for trade in self.ib.openTrades()
        ]

    # ── Contract Resolution ─────────────────────────────────────

    async def qualify_contract(
        self, symbol_root: str, concrete_symbol: Optional[str] = None, exchange: str = "CME"
    ) -> Optional[dict]:
        """Qualify a futures contract with IBKR and return details."""
        contract = _build_futures_contract(symbol_root, concrete_symbol, exchange)
        qualified = await self.ib.qualifyContractsAsync(contract)
        if not qualified:
            return None
        c = qualified[0]
        return {
            "conId": c.conId,
            "symbol": c.symbol,
            "localSymbol": c.localSymbol,
            "exchange": c.exchange,
            "lastTradeDateOrContractMonth": c.lastTradeDateOrContractMonth,
            "multiplier": c.multiplier,
        }

    async def get_front_month_contract(self, symbol_root: str, exchange: str = "CME") -> Optional[dict]:
        """Resolve front-month contract for a symbol root."""
        contract = Future(symbol=symbol_root, exchange=exchange)
        qualified = await self.ib.qualifyContractsAsync(contract)
        if not qualified:
            return None
        c = qualified[0]
        return {
            "conId": c.conId,
            "symbol": c.symbol,
            "localSymbol": c.localSymbol,
            "lastTradeDateOrContractMonth": c.lastTradeDateOrContractMonth,
        }

    # ── stale_ack Handling ──────────────────────────────────────

    async def _wait_for_ack(self, trade: Trade) -> str:
        """
        Two-stage acknowledgement handling:
        Stage 1: Wait ack_timeout_ms for initial broker ack.
        Stage 2: If stale, re-query broker up to reconcile_timeout_ms, then escalate.
        Returns: 'acknowledged', 'filled', 'cancelled', 'rejected',
                 'stale_ack', or 'unknown_needs_reconcile'.
        """
        # Stage 1: Wait for initial acknowledgement
        deadline = time.monotonic() + (self.ack_timeout_ms / 1000.0)
        while time.monotonic() < deadline:
            status = trade.orderStatus.status
            if status in ("Submitted", "PreSubmitted"):
                return "acknowledged"
            if status == "Filled":
                return "filled"
            if status in ("Cancelled", "ApiCancelled"):
                return "cancelled"
            if status in ("Inactive",):
                return "rejected"
            await asyncio.sleep(0.1)

        # Stage 1 failed — stale_ack
        order_id = trade.order.orderId
        logger.warning("stale_ack: order %s no ack within %dms — starting reconciliation",
                        order_id, self.ack_timeout_ms)

        # Stage 2: Re-query broker state up to reconcile_timeout_ms
        reconcile_deadline = time.monotonic() + (self.reconcile_timeout_ms / 1000.0)
        while time.monotonic() < reconcile_deadline:
            try:
                # Re-query from IB
                status = trade.orderStatus.status
                if status in ("Submitted", "PreSubmitted"):
                    logger.info("stale_ack resolved: order %s now acknowledged", order_id)
                    return "acknowledged"
                if status == "Filled":
                    logger.info("stale_ack resolved: order %s filled", order_id)
                    return "filled"
                if status in ("Cancelled", "ApiCancelled"):
                    return "cancelled"
                if status in ("Inactive",):
                    return "rejected"
            except Exception as e:
                logger.error("Reconciliation query failed for order %s: %s", order_id, e)
            await asyncio.sleep(1.0)

        # Stage 2 exhausted — escalate to unknown_needs_reconcile
        logger.error(
            "unknown_needs_reconcile: order %s unresolved after %dms — manual intervention required",
            order_id, self.ack_timeout_ms + self.reconcile_timeout_ms,
        )
        return "unknown_needs_reconcile"

    # ── Event Handlers ──────────────────────────────────────────

    def _fire_callback(self, callback: Optional[Callable], data) -> None:
        """Safely fire a callback, handling both sync and async."""
        if not callback:
            return
        try:
            result = callback(data)
            if asyncio.iscoroutine(result):
                asyncio.create_task(result)
        except Exception as e:
            logger.error("Callback error: %s", e)

    def _handle_exec_details(self, trade: Trade, fill) -> None:
        """Handle execution/fill event from IBKR."""
        data = {
            "event": "fill",
            "broker_order_id": str(trade.order.orderId),
            "client_order_id": trade.order.orderRef,
            "symbol": trade.contract.localSymbol,
            "filled_qty": fill.execution.shares,
            "filled_price": fill.execution.price,
            "commission": fill.commissionReport.commission if fill.commissionReport else None,
            "filled_at": fill.execution.time.isoformat() if fill.execution.time else None,
        }
        logger.info("IBKR fill: order=%s qty=%s price=%s", data["broker_order_id"], data["filled_qty"], data["filled_price"])
        self._fire_callback(self._on_fill, data)

    def _handle_order_status(self, trade: Trade) -> None:
        """Handle order status change from IBKR."""
        data = self._normalize_trade_status(trade)
        logger.debug("IBKR order status: %s -> %s", data["broker_order_id"], data["status"])
        self._fire_callback(self._on_order_status, data)

    def _handle_error(self, reqId, errorCode, errorString, contract) -> None:
        """Handle error from IBKR."""
        logger.error("IBKR error: reqId=%s code=%s msg=%s", reqId, errorCode, errorString)
        self._fire_callback(self._on_error, {
            "reqId": reqId, "code": errorCode, "message": errorString,
            "contract": str(contract) if contract else None,
        })

    def _handle_disconnect(self) -> None:
        """Handle disconnect from IB Gateway."""
        logger.warning("IBKR disconnected — initiating reconnect")
        self._connected = False
        self._fire_callback(self._on_disconnect, None)
        # Start reconnection
        self._reconnect_task = asyncio.create_task(self._reconnect_loop())

    # ── Reconnection ────────────────────────────────────────────

    async def _reconnect_loop(self) -> None:
        """Exponential backoff reconnection loop."""
        delays = [1, 2, 5, 10, 15, 30, 60]
        for attempt, delay in enumerate(delays, 1):
            logger.info("IBKR reconnect attempt %d in %ds...", attempt, delay)
            await asyncio.sleep(delay)
            try:
                success = await self.connect()
                if success:
                    logger.info("IBKR reconnected on attempt %d", attempt)
                    return
            except Exception as e:
                logger.warning("IBKR reconnect attempt %d failed: %s", attempt, e)

        logger.error("IBKR reconnection failed after %d attempts — manual intervention required", len(delays))

    # ── Helpers ─────────────────────────────────────────────────

    def _normalize_trade_status(self, trade: Trade) -> dict:
        """Normalize IBKR trade to standard dict."""
        ib_status = trade.orderStatus.status
        status_map = {
            "PendingSubmit": "pending_submit",
            "PreSubmitted": "acknowledged",
            "Submitted": "acknowledged",
            "Filled": "filled",
            "Cancelled": "cancelled",
            "ApiCancelled": "cancelled",
            "Inactive": "rejected",
        }
        status = status_map.get(ib_status, "unknown_needs_reconcile")

        return {
            "broker_order_id": str(trade.order.orderId),
            "client_order_id": trade.order.orderRef,
            "symbol": trade.contract.localSymbol or trade.contract.symbol,
            "status": status,
            "filled_qty": trade.orderStatus.filled,
            "remaining_qty": trade.orderStatus.remaining,
            "avg_fill_price": trade.orderStatus.avgFillPrice,
            "last_fill_price": trade.orderStatus.lastFillPrice,
        }
