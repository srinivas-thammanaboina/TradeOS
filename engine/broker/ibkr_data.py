"""
IBKR Market Data Adapter — real-time quotes, trades, historical bars.
Uses ib_insync for IB Gateway data feeds.
"""

import asyncio
import logging
import time as time_mod
from datetime import date, datetime, time
from typing import Callable, Optional

from ib_insync import IB, Contract, Future, util

from engine.broker.adapter import MarketDataAdapter

logger = logging.getLogger(__name__)


class IBKRMarketDataAdapter(MarketDataAdapter):
    """
    Market data adapter for Interactive Brokers.
    Manages quote/trade subscriptions and historical data requests.
    """

    def __init__(self, ib: IB):
        self.ib = ib

        # Subscription tracking
        self._quote_subscriptions: dict[str, Contract] = {}  # symbol -> contract
        self._trade_subscriptions: dict[str, Contract] = {}
        self._quote_callback: Optional[Callable] = None
        self._trade_callback: Optional[Callable] = None

        # Latest data cache
        self._last_quotes: dict[str, dict] = {}
        self._last_trades: dict[str, dict] = {}

        # CR2-9: Handler attachment guard
        self._handler_attached: bool = False

        # Watchdog
        self._last_data_time: float = 0.0
        self._watchdog_task: Optional[asyncio.Task] = None
        self._running = False

    # ── Real-time Quotes ────────────────────────────────────────

    async def subscribe_quotes(self, symbols: list[str], callback: Callable) -> None:
        """Subscribe to real-time quote updates for futures contracts."""
        self._quote_callback = callback

        for symbol in symbols:
            if symbol in self._quote_subscriptions:
                continue

            contract = Future(localSymbol=symbol, exchange="CME")
            qualified = await self.ib.qualifyContractsAsync(contract)
            if not qualified:
                logger.warning("Could not qualify contract for quotes: %s", symbol)
                continue

            contract = qualified[0]
            self._quote_subscriptions[symbol] = contract

            # Request market data
            self.ib.reqMktData(contract, genericTickList="", snapshot=False)
            logger.info("Subscribed to quotes: %s", symbol)

        # Wire up the pending tickers handler (only once)
        if not self._handler_attached:
            self.ib.pendingTickersEvent += self._handle_tickers
            self._handler_attached = True

        # Start watchdog
        if not self._running:
            self._running = True
            self._last_data_time = time_mod.monotonic()
            self._watchdog_task = asyncio.create_task(self._watchdog_loop())

    async def subscribe_trades(self, symbols: list[str], callback: Callable) -> None:
        """Subscribe to real-time trade (last) updates."""
        self._trade_callback = callback
        # In IBKR, trade data comes via the same reqMktData stream
        # The callback will receive last trade price via ticker updates
        for symbol in symbols:
            if symbol not in self._quote_subscriptions:
                await self.subscribe_quotes([symbol], callback)

    async def unsubscribe(self, symbol: str) -> None:
        """Unsubscribe from a symbol's market data."""
        if symbol in self._quote_subscriptions:
            contract = self._quote_subscriptions.pop(symbol)
            self.ib.cancelMktData(contract)
            logger.info("Unsubscribed from: %s", symbol)

    # ── Quote Data Access ───────────────────────────────────────

    async def get_last_trade(self, contract_symbol: str) -> dict:
        """Get last trade price for a contract."""
        if contract_symbol in self._last_trades:
            return self._last_trades[contract_symbol]

        # Snapshot request if not subscribed
        contract = Future(localSymbol=contract_symbol, exchange="CME")
        qualified = await self.ib.qualifyContractsAsync(contract)
        if not qualified:
            return {"symbol": contract_symbol, "price": None, "error": "not_qualified"}

        ticker = self.ib.reqMktData(qualified[0], snapshot=True)
        await asyncio.sleep(2)  # Wait for snapshot
        self.ib.cancelMktData(qualified[0])

        return {
            "symbol": contract_symbol,
            "price": ticker.last if ticker.last and ticker.last > 0 else ticker.close,
            "timestamp": datetime.now().isoformat(),
        }

    async def get_top_of_book(self, contract_symbol: str) -> dict:
        """Get current bid/ask for a contract."""
        if contract_symbol in self._last_quotes:
            return self._last_quotes[contract_symbol]
        return {"symbol": contract_symbol, "bid": None, "ask": None}

    # ── Historical Data ─────────────────────────────────────────

    async def get_historical_bars(
        self,
        contract_symbol: str,
        timeframe: str,
        start: date,
        end: date,
        exchange: str = "CME",
        use_rth: bool = True,
    ) -> list[dict]:
        """
        Get historical OHLCV bars from IBKR.
        timeframe: '1 min', '5 mins', '1 hour', '1 day'
        use_rth: If True, only return Regular Trading Hours data.
        """
        contract = Future(localSymbol=contract_symbol, exchange=exchange)
        qualified = await self.ib.qualifyContractsAsync(contract)
        if not qualified:
            logger.warning("Could not qualify contract for history: %s", contract_symbol)
            return []

        contract = qualified[0]
        duration_days = (end - start).days + 1

        bars = await self.ib.reqHistoricalDataAsync(
            contract,
            endDateTime=end.strftime("%Y%m%d 23:59:59"),
            durationStr=f"{duration_days} D",
            barSizeSetting=timeframe,
            whatToShow="TRADES",
            useRTH=use_rth,
            formatDate=1,
        )

        result = []
        for bar in bars:
            result.append({
                "timestamp": bar.date.isoformat() if hasattr(bar.date, "isoformat") else str(bar.date),
                "open": bar.open,
                "high": bar.high,
                "low": bar.low,
                "close": bar.close,
                "volume": bar.volume,
                "symbol": contract_symbol,
            })

        logger.info("Fetched %d bars for %s (%s)", len(result), contract_symbol, timeframe)
        return result

    # ── Disconnect ──────────────────────────────────────────────

    async def disconnect(self) -> None:
        """Cancel all subscriptions and stop watchdog."""
        self._running = False
        if self._watchdog_task:
            self._watchdog_task.cancel()
            try:
                await self._watchdog_task
            except asyncio.CancelledError:
                pass

        for symbol, contract in list(self._quote_subscriptions.items()):
            self.ib.cancelMktData(contract)
        self._quote_subscriptions.clear()
        self._trade_subscriptions.clear()
        self._handler_attached = False
        logger.info("Market data disconnected — all subscriptions cancelled")

    # ── Internal Handlers ───────────────────────────────────────

    def _handle_tickers(self, tickers) -> None:
        """Handle real-time ticker updates from IBKR."""
        self._last_data_time = time_mod.monotonic()

        for ticker in tickers:
            symbol = ticker.contract.localSymbol or ticker.contract.symbol
            if not symbol:
                continue

            quote = {
                "symbol": symbol,
                "bid": ticker.bid if ticker.bid and ticker.bid > 0 else None,
                "ask": ticker.ask if ticker.ask and ticker.ask > 0 else None,
                "last": ticker.last if ticker.last and ticker.last > 0 else None,
                "volume": ticker.volume,
                "timestamp": datetime.now().isoformat(),
            }

            # Compute mid if possible
            if quote["bid"] and quote["ask"]:
                quote["mid"] = (quote["bid"] + quote["ask"]) / 2.0
                quote["spread"] = quote["ask"] - quote["bid"]

            self._last_quotes[symbol] = quote
            self._last_trades[symbol] = {
                "symbol": symbol,
                "price": quote["last"],
                "timestamp": quote["timestamp"],
            }

            # Fire quote callback
            if self._quote_callback:
                try:
                    self._quote_callback(quote)
                except Exception as e:
                    logger.error("Quote callback error for %s: %s", symbol, e)

            # CR2-9: Fire trade callback with last price data
            if self._trade_callback:
                try:
                    self._trade_callback({
                        "symbol": symbol,
                        "price": quote["last"],
                        "timestamp": quote["timestamp"],
                    })
                except Exception as e:
                    logger.error("Trade callback error for %s: %s", symbol, e)

    # ── Watchdog ────────────────────────────────────────────────

    async def _watchdog_loop(self) -> None:
        """Monitor data feed health — log warning if no data for 60s during RTH."""
        import pytz
        et = pytz.timezone("America/New_York")

        while self._running:
            try:
                await asyncio.sleep(30)
                now_et = datetime.now(et).time()
                if now_et < time(9, 30) or now_et >= time(16, 0):
                    continue  # Only monitor during RTH

                elapsed = time_mod.monotonic() - self._last_data_time
                if elapsed > 60:
                    logger.warning(
                        "Market data silence for %.0fs during RTH — possible feed issue",
                        elapsed,
                    )
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error("Data watchdog error: %s", e)
                await asyncio.sleep(5)

    # ── State Inspection ────────────────────────────────────────

    @property
    def subscribed_symbols(self) -> list[str]:
        return list(self._quote_subscriptions.keys())

    def get_cached_quote(self, symbol: str) -> Optional[dict]:
        return self._last_quotes.get(symbol)
