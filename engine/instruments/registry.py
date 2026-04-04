"""
Instrument specification registry for futures.
All tick economics must come from here, never hardcoded in strategy code.
"""

import logging
from decimal import Decimal
from pathlib import Path
from typing import Optional

import yaml

from engine.domain.models import InstrumentSpec

logger = logging.getLogger(__name__)

SPECS_PATH = Path(__file__).parent / "specs.yaml"


def _load_specs_from_yaml() -> dict[str, InstrumentSpec]:
    """Load instrument specs from YAML file."""
    if not SPECS_PATH.exists():
        raise FileNotFoundError(f"Instrument specs file not found: {SPECS_PATH}")

    with open(SPECS_PATH) as f:
        data = yaml.safe_load(f)

    specs = {}
    for root, fields in data.get("instruments", {}).items():
        from datetime import time
        spec = InstrumentSpec(
            symbol_root=root,
            display_name=fields.get("display_name", root),
            exchange=fields.get("exchange", "CME"),
            product_group=fields.get("product_group", "equity_index"),
            contract_size=fields.get("contract_size", 1),
            point_value=Decimal(str(fields.get("point_value", "5.00"))),
            tick_size=Decimal(str(fields.get("tick_size", "0.25"))),
            tick_value=Decimal(str(fields.get("tick_value", "1.25"))),
            currency=fields.get("currency", "USD"),
            rth_open=_parse_time(fields.get("rth_open")),
            rth_close=_parse_time(fields.get("rth_close")),
            globex_open=_parse_time(fields.get("globex_open")),
            globex_close=_parse_time(fields.get("globex_close")),
            maintenance_break_start=_parse_time(fields.get("maintenance_break_start")),
            maintenance_break_end=_parse_time(fields.get("maintenance_break_end")),
            expiry_cycle=fields.get("expiry_cycle", "quarterly"),
            rollover_convention=fields.get("rollover_convention", "volume_crossover"),
            price_precision=fields.get("price_precision", 2),
            min_order_size=fields.get("min_order_size", 1),
            max_size_student=fields.get("max_size_student", 2),
            max_size_apprentice=fields.get("max_size_apprentice", 5),
            max_size_autonomous=fields.get("max_size_autonomous", 10),
        )
        specs[root] = spec
    return specs


def _parse_time(val: Optional[str]):
    """Parse HH:MM string to datetime.time."""
    if not val:
        return None
    from datetime import time
    parts = val.split(":")
    return time(int(parts[0]), int(parts[1]))


class InstrumentRegistry:
    """
    Central registry for futures instrument specifications.
    All risk calculations must use tick_size, tick_value, point_value from here.
    """

    def __init__(self):
        self._specs: dict[str, InstrumentSpec] = {}

    def load(self) -> None:
        """Load specs from YAML at startup."""
        self._specs = _load_specs_from_yaml()
        logger.info("Loaded %d instrument specs: %s", len(self._specs), list(self._specs.keys()))

    def get(self, symbol_root: str) -> Optional[InstrumentSpec]:
        """Get spec for a symbol root (e.g., 'MES', 'ES')."""
        return self._specs.get(symbol_root.upper())

    def get_or_raise(self, symbol_root: str) -> InstrumentSpec:
        """Get spec or raise KeyError."""
        spec = self.get(symbol_root)
        if not spec:
            raise KeyError(f"No instrument spec found for: {symbol_root}")
        return spec

    def get_tick_value(self, symbol_root: str) -> Decimal:
        """Get tick value in dollars for one contract."""
        return self.get_or_raise(symbol_root).tick_value

    def ticks_to_dollars(self, symbol_root: str, ticks: int, qty: int = 1) -> Decimal:
        """Convert ticks to dollar value."""
        spec = self.get_or_raise(symbol_root)
        return spec.tick_value * ticks * qty

    def dollars_to_ticks(self, symbol_root: str, dollars: Decimal, qty: int = 1) -> int:
        """Convert dollar amount to approximate tick count."""
        spec = self.get_or_raise(symbol_root)
        if spec.tick_value <= 0 or qty <= 0:
            return 0
        return int(dollars / (spec.tick_value * qty))

    def points_to_ticks(self, symbol_root: str, points: Decimal) -> int:
        """Convert points to ticks."""
        spec = self.get_or_raise(symbol_root)
        if spec.tick_size <= 0:
            return 0
        return int(points / spec.tick_size)

    def max_size_for_phase(self, symbol_root: str, phase: str) -> int:
        """Get maximum position size for a phase."""
        spec = self.get_or_raise(symbol_root)
        phase_map = {
            "student": spec.max_size_student,
            "apprentice": spec.max_size_apprentice,
            "autonomous": spec.max_size_autonomous,
        }
        return phase_map.get(phase.lower(), spec.max_size_student)

    @property
    def all_roots(self) -> list[str]:
        """All registered symbol roots."""
        return list(self._specs.keys())

    @property
    def all_specs(self) -> dict[str, InstrumentSpec]:
        return dict(self._specs)
