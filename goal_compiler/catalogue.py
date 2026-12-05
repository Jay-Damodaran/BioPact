"""Loads the metric catalogue: the fixed list of daily metrics the wristband provides.

Jay owns the real catalogue at DB/metric_catalogue.json. Until it exists, the sample
in goal_compiler/agent/sample_metric_catalogue.json (same format) is used. The goal
compiler may only choose metrics from this list.
"""
import json
from functools import lru_cache
from pathlib import Path
from typing import Dict, List, Optional

from pydantic import BaseModel

import configs

JAY_CATALOGUE = configs.ROOT / "DB" / "metric_catalogue.json"
SAMPLE_CATALOGUE = Path(__file__).resolve().parent / "agent" / "sample_metric_catalogue.json"


class Metric(BaseModel):
    id: str
    label: str
    unit: str
    category: str
    direction: str  # higher_is_better | lower_is_better | consistency
    shareable: bool  # False = never shown to other people (e.g. HRV)
    description: str
    source: str


class Catalogue(BaseModel):
    metrics: List[Metric]
    path: str

    def by_id(self) -> Dict[str, Metric]:
        return {m.id: m for m in self.metrics}

    def get(self, metric_id: str) -> Optional[Metric]:
        return self.by_id().get(metric_id)

    def for_prompt(self) -> str:
        lines = []
        for m in self.metrics:
            lines.append(f"- {m.id} ({m.category}; unit: {m.unit}; {m.direction.replace('_', ' ')}): {m.description}")
        return "\n".join(lines)


def load_catalogue(path: Optional[Path] = None) -> Catalogue:
    chosen = Path(path) if path else (JAY_CATALOGUE if JAY_CATALOGUE.exists() else SAMPLE_CATALOGUE)
    data = json.loads(chosen.read_text())
    return Catalogue(metrics=[Metric(**m) for m in data["metrics"]], path=str(chosen))


@lru_cache(maxsize=1)
def default_catalogue() -> Catalogue:
    return load_catalogue()
