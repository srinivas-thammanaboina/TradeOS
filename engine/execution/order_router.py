"""
Futures order router — normalized intents, broker translation, idempotency, retry, stale_ack.
The router does NOT write trade_decisions — engine writes those BEFORE calling the router.
"""

import asyncio
import logging
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)

RETRY_BACKOFF = [1, 3, 5]
NON_RETRYABLE = {"rejected", "cancelled", "not_found", "400", "401", "403"}


@dataclass
class OrderResult:
    submitted: bool
    order_db_id: Optional[int] = None
    broker_order_id: Optional[str] = None
    client_order_id: Optional[str] = None
    status: Optional[str] = None
    reason: Optional[str] = None
    attempt: int = 1
    bracket_ids: Optional[dict] = None  # {parent_id, stop_id, target_id}


def build_client_order_id(session_date: date, setup_id: str, action: str, attempt: int) -> str:
    """Idempotent client order ID: 2025-04-03_MES-SETUP-1_entry_1"""
    return f"{session_date}_{setup_id}_{action}_{attempt}"


class FuturesOrderRouter:
    """
    Routes order intents through the broker adapter with:
    - Client-order-id idempotency
    - Duplicate detection
    - Retry with exponential backoff
    - stale_ack detection and freeze
    - Every attempt logged to DB
    """

    def __init__(self, broker_adapter, db_pool, settings):
        self.broker = broker_adapter
        self.db_pool = db_pool
        self.max_attempts = settings.ORDER_MAX_RETRY_ATTEMPTS
        self._frozen_intents: set[str] = set()  # Frozen due to stale_ack

    async def submit_entry(
        self,
        session_id: int,
        decision_id: int,
        setup_id: str,
        instrument_root: str,
        contract_symbol: str,
        side: str,
        qty: int,
        order_type: str = "market",
        price: Optional[float] = None,
        session_date: Optional[date] = None,
    ) -> OrderResult:
        """Submit an entry order. Decision must already exist in DB."""
        session_date = session_date or date.today()
        action = "entry"
        intent_key = f"{session_date}_{setup_id}_{action}"

        # Check frozen intents (stale_ack)
        if intent_key in self._frozen_intents:
            return OrderResult(
                submitted=False, status="frozen",
                reason=f"intent_frozen_stale_ack: {intent_key}",
            )

        # Check duplicate
        dup = await self._check_duplicate(session_id, setup_id, action, session_date)
        if dup:
            return dup

        return await self._submit_with_retry(
            session_id=session_id, decision_id=decision_id,
            session_date=session_date, setup_id=setup_id,
            instrument_root=instrument_root, contract_symbol=contract_symbol,
            side=side, qty=qty, action=action,
            order_type=order_type, price=price,
        )

    async def submit_exit(
        self,
        session_id: int,
        decision_id: int,
        position_id: int,
        instrument_root: str,
        contract_symbol: str,
        side: str,
        qty: int,
        exit_reason: str,
        order_type: str = "market",
        price: Optional[float] = None,
        session_date: Optional[date] = None,
    ) -> OrderResult:
        """Submit an exit order."""
        session_date = session_date or date.today()
        setup_id = f"pos-{position_id}"
        action = f"exit_{exit_reason}"

        return await self._submit_with_retry(
            session_id=session_id, decision_id=decision_id,
            session_date=session_date, setup_id=setup_id,
            instrument_root=instrument_root, contract_symbol=contract_symbol,
            side=side, qty=qty, action=action,
            order_type=order_type, price=price,
        )

    async def submit_bracket_entry(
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
        session_date: Optional[date] = None,
    ) -> OrderResult:
        """Submit a bracket entry order (entry + stop + target)."""
        session_date = session_date or date.today()
        client_order_id = build_client_order_id(session_date, setup_id, "bracket_entry", 1)

        try:
            result = await self.broker.submit_bracket_order(
                contract_symbol=contract_symbol,
                qty=qty, side=side,
                entry_type=entry_type, entry_price=entry_price,
                stop_price=stop_price, target_price=target_price,
                client_order_id=client_order_id,
            )

            status = result.get("status", "pending_submit")
            broker_id = result.get("broker_order_id")
            bracket = result.get("bracket")

            # Write parent order to DB
            order_id = await self._write_order(
                session_id, decision_id, client_order_id,
                instrument_root, contract_symbol, side, qty,
                "bracket", 1, broker_id, status,
                bracket_group_id=client_order_id,
            )

            # Handle stale_ack
            if status == "stale_ack":
                self._frozen_intents.add(f"{session_date}_{setup_id}_bracket_entry")
                logger.warning("stale_ack on bracket entry: %s — intent frozen", client_order_id)

            return OrderResult(
                submitted=status not in ("rejected", "stale_ack"),
                order_db_id=order_id,
                broker_order_id=broker_id,
                client_order_id=client_order_id,
                status=status,
                bracket_ids=bracket,
                attempt=1,
            )

        except Exception as e:
            logger.error("Bracket entry failed: %s", e)
            await self._write_order(
                session_id, decision_id, client_order_id,
                instrument_root, contract_symbol, side, qty,
                "bracket", 1, status="rejected", reject_reason=str(e),
                bracket_group_id=client_order_id,
            )
            return OrderResult(submitted=False, status="rejected", reason=str(e))

    async def _submit_with_retry(
        self, session_id, decision_id, session_date, setup_id,
        instrument_root, contract_symbol, side, qty, action,
        order_type="market", price=None,
    ) -> OrderResult:
        """Submit with retry and stale_ack detection."""
        last_error = None

        for attempt in range(1, self.max_attempts + 1):
            client_order_id = build_client_order_id(session_date, setup_id, action, attempt)

            try:
                result = await self.broker.submit_order(
                    contract_symbol=contract_symbol,
                    qty=qty, side=side, order_type=order_type,
                    client_order_id=client_order_id, price=price,
                )

                status = result.get("status", "pending_submit")
                broker_id = result.get("broker_order_id")

                order_id = await self._write_order(
                    session_id, decision_id, client_order_id,
                    instrument_root, contract_symbol, side, qty,
                    order_type, attempt, broker_id, status,
                )

                # Handle stale_ack
                if status == "stale_ack":
                    intent_key = f"{session_date}_{setup_id}_{action}"
                    self._frozen_intents.add(intent_key)
                    logger.warning("stale_ack: %s — freezing intent", client_order_id)
                    return OrderResult(
                        submitted=False, order_db_id=order_id,
                        broker_order_id=broker_id, client_order_id=client_order_id,
                        status="stale_ack", reason="ack_timeout", attempt=attempt,
                    )

                return OrderResult(
                    submitted=status not in ("rejected", "cancelled"),
                    order_db_id=order_id, broker_order_id=broker_id,
                    client_order_id=client_order_id, status=status,
                    attempt=attempt,
                )

            except Exception as e:
                last_error = e
                error_type = self._classify_error(e)
                logger.warning("Order attempt %d/%d failed: %s (%s)", attempt, self.max_attempts, e, error_type)

                await self._write_order(
                    session_id, decision_id, client_order_id,
                    instrument_root, contract_symbol, side, qty,
                    order_type, attempt, status="rejected", reject_reason=str(e),
                )

                if error_type in NON_RETRYABLE:
                    return OrderResult(submitted=False, status="rejected", reason=str(e), attempt=attempt)

                if attempt < self.max_attempts:
                    backoff = RETRY_BACKOFF[min(attempt - 1, len(RETRY_BACKOFF) - 1)]
                    await asyncio.sleep(backoff)

        return OrderResult(
            submitted=False, status="failed",
            reason=f"All {self.max_attempts} attempts failed: {last_error}",
            attempt=self.max_attempts,
        )

    async def _check_duplicate(self, session_id, setup_id, action, session_date) -> Optional[OrderResult]:
        """Check for existing non-failed order for this intent."""
        prefix = f"{session_date}_{setup_id}_{action}_"
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """SELECT id, client_order_id, status FROM orders
                   WHERE session_id = $1
                   AND client_order_id >= $2 AND client_order_id < $3
                   AND status NOT IN ('cancelled', 'rejected')
                   LIMIT 1""",
                session_id, prefix, prefix[:-1] + chr(ord("_") + 1),
            )
        if row:
            logger.warning("Duplicate prevented: %s", setup_id)
            return OrderResult(
                submitted=False, client_order_id=row["client_order_id"],
                status=row["status"], reason="duplicate_prevented",
            )
        return None

    async def _write_order(
        self, session_id, decision_id, client_order_id,
        instrument_root, contract_symbol, side, qty,
        order_intent, attempt, broker_order_id=None,
        status="pending_submit", reject_reason=None,
        bracket_group_id=None,
    ) -> int:
        """Write order to DB. Returns order ID."""
        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """INSERT INTO orders
                   (session_id, decision_id, client_order_id, instrument_root,
                    contract_symbol, side, qty, order_intent, broker_order_id,
                    status, attempt_number, reject_reason, bracket_group_id)
                   VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13)
                   RETURNING id""",
                session_id, decision_id, client_order_id,
                instrument_root, contract_symbol, side, qty,
                order_intent, broker_order_id, status, attempt,
                reject_reason, bracket_group_id,
            )
        return row["id"]

    def _classify_error(self, error: Exception) -> str:
        msg = str(error).lower()
        if "timeout" in msg: return "timeout"
        if "connection" in msg: return "connection_error"
        if "rejected" in msg: return "rejected"
        if "cancelled" in msg: return "cancelled"
        return "unknown"

    def unfreeze_intent(self, intent_key: str) -> None:
        """Unfreeze an intent after reconciliation resolves it."""
        self._frozen_intents.discard(intent_key)
