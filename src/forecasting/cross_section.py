"""Cross-sectional ranks and z-scores across stocks on each prediction date.

Stock-vs-benchmark forecasts are largely cross-sectional. Ranking features per
date removes market-wide regime levels that are shared by every name.
"""

from __future__ import annotations

from collections import defaultdict
from statistics import mean, pstdev

from src.forecasting.dataset import FEATURE_NAMES, Sample

# Raw features that receive cross-sectional transforms.
CS_BASE_FEATURES = (
    "ret_1",
    "ret_5",
    "ret_20",
    "vol_20",
    "rel_ret_20",
    "drawdown_60",
)

CS_FEATURE_NAMES = tuple(
    name
    for base in CS_BASE_FEATURES
    for name in (f"{base}_cs_rank", f"{base}_cs_z")
)

ALL_FEATURE_NAMES = FEATURE_NAMES + CS_FEATURE_NAMES


def enrich_cross_section(samples: list[Sample]) -> list[Sample]:
    """Add per-date cross-sectional rank and z-score features in place copies."""
    by_date: dict[object, list[Sample]] = defaultdict(list)
    for sample in samples:
        by_date[sample.prediction_date].append(sample)
    enriched: list[Sample] = []
    for _day, group in by_date.items():
        transforms = {base: _rank_and_z([item.features.get(base) for item in group]) for base in CS_BASE_FEATURES}
        for index, sample in enumerate(group):
            features = dict(sample.features)
            for base, (ranks, zscores) in transforms.items():
                features[f"{base}_cs_rank"] = ranks[index]
                features[f"{base}_cs_z"] = zscores[index]
            enriched.append(sample.model_copy(update={"features": features}))
    return enriched


def _rank_and_z(values: list[float | None]) -> tuple[list[float], list[float]]:
    present = [(index, value) for index, value in enumerate(values) if value is not None]
    ranks = [0.5] * len(values)
    zscores = [0.0] * len(values)
    if not present:
        return ranks, zscores
    if len(present) == 1:
        ranks[present[0][0]] = 0.5
        zscores[present[0][0]] = 0.0
        return ranks, zscores
    ordered = sorted(present, key=lambda item: item[1])
    for rank_index, (row_index, _value) in enumerate(ordered):
        ranks[row_index] = rank_index / (len(ordered) - 1)
    numbers = [value for _index, value in present]
    centre = mean(numbers)
    spread = pstdev(numbers)
    for row_index, value in present:
        zscores[row_index] = 0.0 if spread == 0 else (value - centre) / spread
    return ranks, zscores
