"""
Playbook registry — canonical library of reusable trading playbooks.
Stored in DB and version-controlled YAML. Supports round-trip export.
"""

import json
import logging
from pathlib import Path
from typing import Optional

import yaml

logger = logging.getLogger(__name__)

PLAYBOOKS_YAML = Path(__file__).parent / "seed_playbooks.yaml"


class PlaybookRegistry:
    """
    Manages the canonical playbook library.
    - Seeds from YAML on first run
    - Loads from DB for runtime use
    - Supports export back to YAML for version control
    """

    def __init__(self, db_pool):
        self.db_pool = db_pool
        self._cache: dict[str, dict] = {}

    async def load(self) -> None:
        """Load playbooks from DB into cache."""
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM playbooks WHERE status != 'retired'")
        self._cache = {row["playbook_code"]: dict(row) for row in rows}
        logger.info("Loaded %d playbooks from DB", len(self._cache))

    async def seed_from_yaml(self) -> int:
        """Seed playbooks from YAML. Skips existing codes. Returns count seeded."""
        if not PLAYBOOKS_YAML.exists():
            logger.warning("No seed playbooks YAML found at %s", PLAYBOOKS_YAML)
            return 0

        with open(PLAYBOOKS_YAML) as f:
            data = yaml.safe_load(f)

        count = 0
        for pb in data.get("playbooks", []):
            async with self.db_pool.acquire() as conn:
                existing = await conn.fetchrow(
                    "SELECT id FROM playbooks WHERE playbook_code = $1", pb["code"]
                )
                if existing:
                    continue

                await conn.execute(
                    """INSERT INTO playbooks
                       (playbook_code, name, description, status,
                        allowed_instruments, valid_regimes, invalid_regimes,
                        valid_session_windows, invalid_event_windows,
                        default_stop_model, default_target_model, default_partial_logic,
                        expected_hold_time, expected_mae_ticks, expected_mfe_ticks,
                        max_daily_attempts, min_sample_for_promotion)
                       VALUES ($1,$2,$3,'active',$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16)""",
                    pb["code"],
                    pb["name"],
                    pb.get("description"),
                    json.dumps(pb.get("allowed_instruments", [])),
                    json.dumps(pb.get("valid_regimes", [])),
                    json.dumps(pb.get("invalid_regimes", [])),
                    json.dumps(pb.get("valid_session_windows", [])),
                    json.dumps(pb.get("invalid_session_windows", [])),
                    json.dumps(pb.get("default_stop_model")) if pb.get("default_stop_model") else None,
                    json.dumps(pb.get("default_target_model")) if pb.get("default_target_model") else None,
                    json.dumps(pb.get("default_partial_logic")) if pb.get("default_partial_logic") else None,
                    str(pb.get("expected_hold_minutes", "")) + "m" if pb.get("expected_hold_minutes") else None,
                    pb.get("expected_mae_ticks"),
                    pb.get("expected_mfe_ticks"),
                    pb.get("max_daily_attempts", 3),
                    pb.get("min_sample_for_promotion", 30),
                )

                # Create initial version record
                await conn.execute(
                    """INSERT INTO playbook_versions
                       (playbook_id, version, logic_summary, entry_rules_json,
                        exit_rules_json, sizing_policy_json, created_by)
                       VALUES (
                         (SELECT id FROM playbooks WHERE playbook_code = $1),
                         1, $2, NULL, $3, NULL, 'seed'
                       )""",
                    pb["code"],
                    pb.get("description", ""),
                    json.dumps({
                        "stop": pb.get("default_stop_model"),
                        "target": pb.get("default_target_model"),
                        "partials": pb.get("default_partial_logic"),
                    }),
                )
                count += 1

        logger.info("Seeded %d playbooks from YAML", count)
        return count

    async def export_to_yaml(self) -> str:
        """Export current DB playbooks back to YAML format for version control."""
        playbooks = []
        async with self.db_pool.acquire() as conn:
            rows = await conn.fetch("SELECT * FROM playbooks ORDER BY playbook_code")

        for row in rows:
            pb = {
                "code": row["playbook_code"],
                "name": row["name"],
                "description": row["description"],
                "status": row["status"],
                "allowed_instruments": _parse_jsonb(row.get("allowed_instruments")),
                "valid_regimes": _parse_jsonb(row.get("valid_regimes")),
                "invalid_regimes": _parse_jsonb(row.get("invalid_regimes")),
                "valid_session_windows": _parse_jsonb(row.get("valid_session_windows")),
                "max_daily_attempts": row["max_daily_attempts"],
                "min_sample_for_promotion": row["min_sample_for_promotion"],
            }
            if row.get("default_stop_model"):
                pb["default_stop_model"] = _parse_jsonb(row["default_stop_model"])
            if row.get("default_target_model"):
                pb["default_target_model"] = _parse_jsonb(row["default_target_model"])
            if row.get("default_partial_logic"):
                pb["default_partial_logic"] = _parse_jsonb(row["default_partial_logic"])
            if row.get("expected_mae_ticks"):
                pb["expected_mae_ticks"] = row["expected_mae_ticks"]
            if row.get("expected_mfe_ticks"):
                pb["expected_mfe_ticks"] = row["expected_mfe_ticks"]
            playbooks.append(pb)

        return yaml.dump({"playbooks": playbooks}, default_flow_style=False, sort_keys=False)

    # ── Accessors ───────────────────────────────────────────────

    def get(self, playbook_code: str) -> Optional[dict]:
        return self._cache.get(playbook_code)

    def get_all_active(self) -> list[dict]:
        return [pb for pb in self._cache.values() if pb.get("status") == "active"]

    def get_by_regime(self, regime: str) -> list[dict]:
        """Get playbooks valid for a given regime."""
        results = []
        for pb in self.get_all_active():
            valid = _parse_jsonb(pb.get("valid_regimes"))
            invalid = _parse_jsonb(pb.get("invalid_regimes"))
            if regime in invalid:
                continue
            if valid and regime not in valid:
                continue
            results.append(pb)
        return results

    @property
    def all_codes(self) -> list[str]:
        return list(self._cache.keys())

    async def get_version_history(self, playbook_code: str) -> list[dict]:
        """Get version history for a playbook."""
        async with self.db_pool.acquire() as conn:
            pb = await conn.fetchrow(
                "SELECT id FROM playbooks WHERE playbook_code = $1", playbook_code
            )
            if not pb:
                return []
            rows = await conn.fetch(
                """SELECT * FROM playbook_versions
                   WHERE playbook_id = $1 ORDER BY version DESC""",
                pb["id"],
            )
        return [dict(r) for r in rows]

    async def get_daily_stats(self, playbook_code: str, limit: int = 30) -> list[dict]:
        """Get daily stats for a playbook."""
        async with self.db_pool.acquire() as conn:
            pb = await conn.fetchrow(
                "SELECT id FROM playbooks WHERE playbook_code = $1", playbook_code
            )
            if not pb:
                return []
            rows = await conn.fetch(
                """SELECT * FROM playbook_stats_daily
                   WHERE playbook_id = $1 ORDER BY stat_date DESC LIMIT $2""",
                pb["id"], limit,
            )
        return [dict(r) for r in rows]


def _parse_jsonb(val) -> list | dict | None:
    """Parse JSONB field that may be string, list, dict, or None."""
    if val is None:
        return []
    if isinstance(val, (list, dict)):
        return val
    if isinstance(val, str):
        try:
            return json.loads(val)
        except (json.JSONDecodeError, ValueError):
            return []
    return []
