"""
Reconciliation and restart recovery for TradeOS Futures.
On startup and periodically: compare local DB vs broker positions/orders.
Freeze new entries on mismatch. Operator resolution with audit trail.
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class ReconciliationResult:
    matched: list[str] = field(default_factory=list)
    orphan_broker: list[dict] = field(default_factory=list)   # In broker, not in DB
    orphan_local: list[dict] = field(default_factory=list)    # In DB, not in broker
    mismatches: list[dict] = field(default_factory=list)      # Both exist but disagree
    clean: bool = True

    @property
    def has_issues(self) -> bool:
        return bool(self.orphan_broker or self.orphan_local or self.mismatches)


class ReconciliationService:
    """
    Reconciles local DB state with broker truth.
    Freezes new entries when mismatches are detected.
    """

    def __init__(self, broker_adapter, db_pool):
        self.broker = broker_adapter
        self.db_pool = db_pool
        self._entry_frozen = False
        self._freeze_reason: Optional[str] = None

    @property
    def entries_frozen(self) -> bool:
        return self._entry_frozen

    @property
    def freeze_reason(self) -> Optional[str]:
        return self._freeze_reason

    async def reconcile_positions(self, session_id: Optional[int] = None) -> ReconciliationResult:
        """
        Compare broker positions with local DB.
        Returns detailed mismatch report.
        """
        result = ReconciliationResult()

        try:
            # Get broker positions
            broker_positions = await self.broker.get_open_positions()
            broker_by_symbol = {p["symbol"]: p for p in broker_positions}

            # Get local open positions
            async with self.db_pool.acquire() as conn:
                local_rows = await conn.fetch(
                    """SELECT id, contract_symbol, instrument_root, side,
                              remaining_quantity, avg_entry_price
                       FROM positions
                       WHERE exit_time IS NULL AND remaining_quantity > 0"""
                )
            local_by_symbol = {r["contract_symbol"]: dict(r) for r in local_rows}

            # Compare
            all_symbols = set(broker_by_symbol.keys()) | set(local_by_symbol.keys())

            for symbol in all_symbols:
                in_broker = symbol in broker_by_symbol
                in_local = symbol in local_by_symbol

                if in_broker and in_local:
                    # Both exist — check qty match
                    broker_qty = abs(int(broker_by_symbol[symbol].get("qty", 0)))
                    local_qty = local_by_symbol[symbol]["remaining_quantity"]
                    if broker_qty != local_qty:
                        result.mismatches.append({
                            "symbol": symbol,
                            "broker_qty": broker_qty,
                            "local_qty": local_qty,
                            "type": "quantity_mismatch",
                        })
                    else:
                        result.matched.append(symbol)

                elif in_broker and not in_local:
                    result.orphan_broker.append({
                        "symbol": symbol,
                        "broker_qty": broker_by_symbol[symbol].get("qty"),
                        "avg_cost": broker_by_symbol[symbol].get("avg_cost"),
                    })

                elif in_local and not in_broker:
                    result.orphan_local.append({
                        "symbol": symbol,
                        "local_id": local_by_symbol[symbol]["id"],
                        "local_qty": local_by_symbol[symbol]["remaining_quantity"],
                    })

            result.clean = not result.has_issues

            # Freeze entries on any issue
            if result.has_issues:
                self._entry_frozen = True
                self._freeze_reason = (
                    f"reconciliation_mismatch: "
                    f"{len(result.orphan_broker)} orphan_broker, "
                    f"{len(result.orphan_local)} orphan_local, "
                    f"{len(result.mismatches)} mismatches"
                )
                logger.error("RECONCILIATION MISMATCH — entries frozen: %s", self._freeze_reason)
            else:
                logger.info(
                    "Reconciliation clean: %d matched positions", len(result.matched)
                )

            # Persist snapshot
            await self._persist_snapshot(session_id, result)

        except Exception as e:
            logger.error("Reconciliation failed: %s — freezing entries", e)
            self._entry_frozen = True
            self._freeze_reason = f"reconciliation_failed: {e}"
            result.clean = False

        return result

    async def reconcile_orders(self) -> dict:
        """Reconcile open orders between broker and local DB."""
        try:
            broker_orders = await self.broker.get_open_orders()
            broker_ids = {o.get("broker_order_id") for o in broker_orders}

            async with self.db_pool.acquire() as conn:
                local_orders = await conn.fetch(
                    """SELECT id, broker_order_id, status FROM orders
                       WHERE status IN ('pending_submit', 'acknowledged')"""
                )

            stale = []
            for row in local_orders:
                if row["broker_order_id"] and row["broker_order_id"] not in broker_ids:
                    stale.append({"local_id": row["id"], "broker_id": row["broker_order_id"]})

            if stale:
                logger.warning("Found %d stale local orders not in broker", len(stale))

            return {"broker_open": len(broker_orders), "local_open": len(local_orders), "stale": stale}

        except Exception as e:
            logger.error("Order reconciliation failed: %s", e)
            return {"error": str(e)}

    async def resolve_orphan_broker(self, symbol: str, action: str = "track") -> None:
        """
        Resolve an orphan broker position.
        action: 'track' (add to DB for monitoring) or 'flatten' (close it)
        """
        if action == "flatten" and self.broker:
            # Get position details from broker
            positions = await self.broker.get_open_positions()
            for pos in positions:
                if pos["symbol"] == symbol:
                    side = "short" if pos.get("side") == "long" else "long"
                    await self.broker.submit_order(
                        contract_symbol=symbol,
                        qty=abs(int(pos["qty"])),
                        side=side,
                        order_type="market",
                        client_order_id=f"orphan_flatten_{symbol}_{datetime.now().strftime('%H%M%S')}",
                    )
                    logger.warning("Flattened orphan broker position: %s", symbol)
                    break

        # Log operator action
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO operator_actions
                   (action_type, target_type, details, operator)
                   VALUES ('resolve_orphan', 'position', $1, 'system')""",
                json.dumps({"symbol": symbol, "action": action}),
            )

    def unfreeze_entries(self, operator: str = "trader") -> None:
        """Manually unfreeze entries after operator verifies reconciliation."""
        self._entry_frozen = False
        self._freeze_reason = None
        logger.info("Entries unfrozen by %s", operator)

    async def _persist_snapshot(self, session_id: Optional[int], result: ReconciliationResult) -> None:
        """Write reconciliation snapshot to DB."""
        if not self.db_pool:
            return
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                """INSERT INTO reconciliation_snapshots
                   (session_id, broker_positions, local_positions, mismatches, status)
                   VALUES ($1, $2, $3, $4, $5)""",
                session_id,
                json.dumps({"matched": result.matched, "orphan_broker": result.orphan_broker}),
                json.dumps({"orphan_local": result.orphan_local}),
                json.dumps(result.mismatches),
                "matched" if result.clean else "mismatch",
            )
