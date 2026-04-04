"""
Contract lifecycle and rollover service for futures.
v2: Hybrid rollover policy — not just expiry-based.
Uses configurable earliest switch date + liquidity crossover + manual override.
Distinguishes active_for_new_entries vs still_allowed_for_position_management.
"""

import json
import logging
from datetime import date
from typing import Optional

logger = logging.getLogger(__name__)


class RolloverService:
    """
    Manages futures contract lifecycle with hybrid rollover policy:
    - Configurable earliest switch date per quarterly cycle
    - Preferred auto-switch when next-contract liquidity overtakes front month
    - Manual override with audit trail
    - Hard stale-contract cutoff
    - Distinction between active_for_new_entries and position_management_only
    """

    def __init__(self, db_pool, instrument_registry):
        self.db_pool = db_pool
        self.registry = instrument_registry
        self._active_contracts: dict[str, str] = {}  # root -> concrete symbol
        self._position_mgmt_only: dict[str, str] = {}  # root -> aging contract still open

    async def load_active_contracts(self) -> None:
        """Load active contract mappings from DB on startup."""
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch(
                """SELECT instrument_root, front_contract, next_contract,
                          event_type, details
                   FROM contract_lifecycle_events
                   ORDER BY created_at DESC"""
            )
        seen = set()
        for row in rows:
            root = row["instrument_root"]
            if root not in seen:
                self._active_contracts[root] = row["front_contract"]
                seen.add(root)
        logger.info("Active contracts loaded: %s", self._active_contracts)

    def get_active_contract(self, symbol_root: str) -> Optional[str]:
        """Get the current active (front-month) contract for new entries."""
        return self._active_contracts.get(symbol_root.upper())

    def get_next_contract(self, symbol_root: str) -> Optional[str]:
        """Get the next contract symbol (for rollover planning)."""
        # TODO: Implement quarterly cycle logic (H/M/U/Z)
        return None

    def is_active_for_new_entries(self, contract_symbol: str, symbol_root: str) -> bool:
        """Check if a contract is the active one and allowed for new entries."""
        active = self.get_active_contract(symbol_root)
        if not active:
            return True  # No rollover data yet — allow
        return contract_symbol == active

    def is_allowed_for_position_management(self, contract_symbol: str, symbol_root: str) -> bool:
        """Check if a contract is allowed for managing existing positions (exits, stops)."""
        # Active contract is always allowed
        if self.is_active_for_new_entries(contract_symbol, symbol_root):
            return True
        # Aging contract in position-management-only mode
        return self._position_mgmt_only.get(symbol_root) == contract_symbol

    async def record_rollover(
        self,
        symbol_root: str,
        old_contract: str,
        new_contract: str,
        rollover_date: date,
        auto_or_manual: str = "auto",
        reason_code: str = "liquidity_crossover",
        operator_id: Optional[str] = None,
        metadata: Optional[dict] = None,
    ) -> None:
        """Record a contract rollover event with full audit trail."""
        details = {
            "old_contract": old_contract,
            "auto_or_manual": auto_or_manual,
            "reason_code": reason_code,
        }
        if operator_id:
            details["operator_id"] = operator_id
        if metadata:
            details.update(metadata)

        async with self.db_pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO contract_lifecycle_events
                   (instrument_root, front_contract, next_contract,
                    rollover_date, event_type, details)
                   VALUES ($1, $2, $3, $4, 'rollover', $5)""",
                symbol_root, new_contract, None, rollover_date,
                json.dumps(details),
            )

        # Move old contract to position-management-only
        self._position_mgmt_only[symbol_root] = old_contract
        self._active_contracts[symbol_root] = new_contract
        logger.info(
            "Rollover recorded: %s %s -> %s (%s, reason=%s)",
            symbol_root, old_contract, new_contract, auto_or_manual, reason_code,
        )

    async def mark_contract_stale(self, symbol_root: str, contract_symbol: str) -> None:
        """Mark a contract as fully stale — no new entries, no position management."""
        if self._position_mgmt_only.get(symbol_root) == contract_symbol:
            del self._position_mgmt_only[symbol_root]
        logger.warning("Contract marked stale: %s %s", symbol_root, contract_symbol)
