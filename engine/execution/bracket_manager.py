"""
Bracket manager for TradeOS Futures.
Manages parent-child order relationships: entry + stop + target as OCO group.
Handles scale-out partials with stop quantity updates and runner preservation.
"""

import json
import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class BracketState:
    """In-memory state for an active bracket group."""
    group_id: str
    position_id: Optional[int] = None
    entry_order_id: Optional[int] = None
    stop_order_id: Optional[int] = None
    target_order_id: Optional[int] = None
    entry_broker_id: Optional[str] = None
    stop_broker_id: Optional[str] = None
    target_broker_id: Optional[str] = None
    original_qty: int = 0
    remaining_qty: int = 0
    stop_price: float = 0.0
    target_price: float = 0.0
    state: str = "pending"  # pending | active | partial | filled | cancelled


class BracketManager:
    """
    Manages bracket order lifecycle:
    - Creates bracket groups (entry + stop + target)
    - Tracks fill events and updates remaining quantities
    - Handles partial exits: cancels old stop, resubmits with new qty
    - Preserves runner (at least 1 contract remains if partially filled)
    """

    def __init__(self, order_router, broker_adapter, db_pool):
        self.router = order_router
        self.broker = broker_adapter
        self.db_pool = db_pool
        self._brackets: dict[str, BracketState] = {}  # group_id -> state

    def generate_group_id(self) -> str:
        return f"brk-{uuid.uuid4().hex[:12]}"

    async def create_bracket(
        self,
        session_id: int,
        decision_id: int,
        setup_id: str,
        instrument_root: str,
        contract_symbol: str,
        side: str,
        qty: int,
        entry_type: str,
        entry_price: Optional[float],
        stop_price: float,
        target_price: float,
        session_date=None,
    ) -> BracketState:
        """Create and submit a full bracket order group."""
        group_id = self.generate_group_id()

        bracket = BracketState(
            group_id=group_id,
            original_qty=qty,
            remaining_qty=qty,
            stop_price=stop_price,
            target_price=target_price,
            state="pending",
        )

        # Submit bracket through order router
        result = await self.router.submit_bracket_entry(
            session_id=session_id,
            decision_id=decision_id,
            setup_id=setup_id,
            instrument_root=instrument_root,
            contract_symbol=contract_symbol,
            side=side, qty=qty,
            entry_type=entry_type,
            entry_price=entry_price,
            stop_price=stop_price,
            target_price=target_price,
            session_date=session_date,
        )

        if result.submitted and result.bracket_ids:
            bracket.entry_broker_id = result.bracket_ids.get("parent_id")
            bracket.stop_broker_id = result.bracket_ids.get("stop_id")
            bracket.target_broker_id = result.bracket_ids.get("target_id")
            bracket.entry_order_id = result.order_db_id
            bracket.state = "active"
        else:
            bracket.state = "cancelled"
            logger.warning("Bracket creation failed: %s — %s", group_id, result.reason)

        # Persist to DB
        await self._persist_bracket(bracket)
        self._brackets[group_id] = bracket

        logger.info(
            "Bracket created: %s side=%s qty=%d stop=%.2f target=%.2f state=%s",
            group_id, side, qty, stop_price, target_price, bracket.state,
        )
        return bracket

    async def handle_partial_fill(
        self, group_id: str, contracts_to_exit: int, exit_price: float,
        instrument_root: str, contract_symbol: str,
    ) -> Optional[BracketState]:
        """
        Handle a partial exit: reduce bracket qty, update stop order.
        Preserves at least 1 runner contract.
        """
        bracket = self._brackets.get(group_id)
        if not bracket:
            logger.warning("Bracket not found for partial: %s", group_id)
            return None

        new_remaining = bracket.remaining_qty - contracts_to_exit
        # Preserve runner: at least 1 contract
        if new_remaining < 1:
            logger.warning("Partial would remove all contracts — preserving 1 runner")
            contracts_to_exit = bracket.remaining_qty - 1
            new_remaining = 1

        if contracts_to_exit <= 0:
            return bracket

        bracket.remaining_qty = new_remaining
        bracket.state = "partial"

        # Modify stop order quantity via broker
        if bracket.stop_broker_id and self.broker:
            try:
                await self.broker.modify_order(
                    broker_order_id=bracket.stop_broker_id,
                    new_qty=new_remaining,
                )
                logger.info(
                    "Bracket %s stop updated: qty %d -> %d",
                    group_id, bracket.remaining_qty + contracts_to_exit, new_remaining,
                )
            except Exception as e:
                logger.error("Failed to modify stop for %s: %s", group_id, e)

        # Similarly modify target if needed
        if bracket.target_broker_id and self.broker:
            try:
                await self.broker.modify_order(
                    broker_order_id=bracket.target_broker_id,
                    new_qty=new_remaining,
                )
            except Exception as e:
                logger.error("Failed to modify target for %s: %s", group_id, e)

        await self._persist_bracket(bracket)
        return bracket

    async def handle_full_exit(self, group_id: str) -> Optional[BracketState]:
        """Mark bracket as fully filled/closed. Cancel remaining child orders."""
        bracket = self._brackets.get(group_id)
        if not bracket:
            return None

        bracket.remaining_qty = 0
        bracket.state = "filled"

        # Cancel any remaining child orders
        for broker_id in (bracket.stop_broker_id, bracket.target_broker_id):
            if broker_id and self.broker:
                try:
                    await self.broker.cancel_order(broker_id)
                except Exception as e:
                    logger.debug("Cancel child %s (may already be filled): %s", broker_id, e)

        await self._persist_bracket(bracket)
        logger.info("Bracket fully closed: %s", group_id)
        return bracket

    async def cancel_bracket(self, group_id: str) -> Optional[BracketState]:
        """Cancel all orders in a bracket group."""
        bracket = self._brackets.get(group_id)
        if not bracket:
            return None

        for broker_id in (bracket.entry_broker_id, bracket.stop_broker_id, bracket.target_broker_id):
            if broker_id and self.broker:
                try:
                    await self.broker.cancel_order(broker_id)
                except Exception:
                    pass

        bracket.state = "cancelled"
        await self._persist_bracket(bracket)
        logger.info("Bracket cancelled: %s", group_id)
        return bracket

    def get_bracket(self, group_id: str) -> Optional[BracketState]:
        return self._brackets.get(group_id)

    @property
    def active_brackets(self) -> list[BracketState]:
        return [b for b in self._brackets.values() if b.state in ("active", "partial")]

    async def _persist_bracket(self, bracket: BracketState) -> None:
        """Write/update bracket state in DB."""
        if not self.db_pool:
            return
        async with self.db_pool.acquire() as conn:
            existing = await conn.fetchrow(
                "SELECT id FROM bracket_groups WHERE id = $1", bracket.group_id
            )
            if existing:
                await conn.execute(
                    """UPDATE bracket_groups
                       SET state = $1, updated_at = NOW()
                       WHERE id = $2""",
                    bracket.state, bracket.group_id,
                )
            else:
                await conn.execute(
                    """INSERT INTO bracket_groups
                       (id, position_id, entry_order_id, stop_order_id, target_order_id, state)
                       VALUES ($1, $2, $3, $4, $5, $6)""",
                    bracket.group_id, bracket.position_id,
                    bracket.entry_order_id, bracket.stop_order_id,
                    bracket.target_order_id, bracket.state,
                )
