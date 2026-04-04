"""
Broker and market data adapter interfaces for TradeOS Futures.
The engine depends on these interfaces, not broker-specific implementations.
"""

from abc import ABC, abstractmethod
from datetime import date
from typing import Optional


class BrokerAdapter(ABC):
    """Abstract broker adapter for futures trading."""

    @abstractmethod
    async def get_account(self) -> dict:
        """Get account information."""

    @abstractmethod
    async def get_open_positions(self) -> list[dict]:
        """Get all open positions from broker."""

    @abstractmethod
    async def submit_order(
        self,
        contract_symbol: str,
        qty: int,
        side: str,
        order_type: str,
        client_order_id: str,
        price: Optional[float] = None,
        stop_price: Optional[float] = None,
    ) -> dict:
        """Submit an order. Returns order confirmation dict."""

    @abstractmethod
    async def cancel_order(self, broker_order_id: str) -> dict:
        """Cancel an order by broker order ID."""

    @abstractmethod
    async def get_order_status(self, broker_order_id: str) -> dict:
        """Get current status of an order."""

    @abstractmethod
    async def get_open_orders(self) -> list[dict]:
        """Get all open/pending orders."""

    @abstractmethod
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
    ) -> dict:
        """Submit a bracket order (entry + stop + target)."""


class MarketDataAdapter(ABC):
    """Abstract market data adapter."""

    @abstractmethod
    async def get_last_trade(self, contract_symbol: str) -> dict:
        """Get last trade price for a contract."""

    @abstractmethod
    async def get_top_of_book(self, contract_symbol: str) -> dict:
        """Get current bid/ask."""

    @abstractmethod
    async def get_historical_bars(
        self,
        contract_symbol: str,
        timeframe: str,
        start: date,
        end: date,
        use_rth: bool = True,
    ) -> list[dict]:
        """Get historical OHLCV bars."""

    @abstractmethod
    async def subscribe_quotes(self, symbols: list[str], callback) -> None:
        """Subscribe to real-time quote updates."""

    @abstractmethod
    async def subscribe_trades(self, symbols: list[str], callback) -> None:
        """Subscribe to real-time trade updates."""

    @abstractmethod
    async def disconnect(self) -> None:
        """Disconnect all streams."""


class CalendarAdapter(ABC):
    """Abstract calendar/session schedule adapter."""

    @abstractmethod
    async def is_market_open_today(self) -> bool:
        """Check if futures market is open today."""

    @abstractmethod
    async def get_session_schedule(self, target_date: date) -> dict:
        """Get session schedule for a date (RTH times, Globex times, events)."""

    @abstractmethod
    async def get_economic_events(self, target_date: date) -> list[dict]:
        """Get economic events for a date (CPI, FOMC, NFP, etc.)."""
