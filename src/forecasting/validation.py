"""Expanding chronological split.

Training labels must end before the validation prediction date, and validation
labels must end before the test prediction date. There is no random split.
"""

from __future__ import annotations

from pydantic import BaseModel, Field

from src.forecasting.dataset import Sample


class ChronologicalSplit(BaseModel):
    train: list[Sample]
    validation: list[Sample]
    test: list[Sample]
    reason: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.train and self.validation and self.test) and not self.reason


def chronological_split(
    samples: list[Sample],
    *,
    min_train: int,
    val_size: int,
    test_size: int,
) -> ChronologicalSplit:
    labelled = sorted((sample for sample in samples if sample.label is not None and sample.label_end is not None), key=lambda sample: sample.prediction_date)
    empty = ChronologicalSplit(train=[], validation=[], test=[])
    if len(labelled) < min_train + val_size + test_size:
        empty.reason = (
            f"Need at least {min_train + val_size + test_size} labelled sessions and have {len(labelled)}."
        )
        return empty
    test = labelled[-test_size:]
    earlier = [
        sample
        for sample in labelled[: len(labelled) - test_size]
        if sample.label_end is not None and sample.label_end < test[0].prediction_date
    ]
    if len(earlier) < min_train + val_size:
        empty.reason = "The embargo before the test window left too few sessions for training and validation."
        return empty
    validation = earlier[-val_size:]
    train = [
        sample
        for sample in earlier[: len(earlier) - val_size]
        if sample.label_end is not None and sample.label_end < validation[0].prediction_date
    ]
    if len(train) < min_train:
        empty.reason = (
            f"After removing overlapping future labels, {len(train)} training sessions remain. "
            f"The minimum is {min_train}."
        )
        return empty
    if not (train[-1].prediction_date < validation[0].prediction_date < test[0].prediction_date):
        empty.reason = "The chronological order of train, validation, and test is not intact."
        return empty
    if train[-1].label_end is None or train[-1].label_end >= validation[0].prediction_date:
        empty.reason = "A training label overlaps the validation window."
        return empty
    if validation[-1].label_end is None or validation[-1].label_end >= test[0].prediction_date:
        empty.reason = "A validation label overlaps the test window."
        return empty
    return ChronologicalSplit(train=train, validation=validation, test=test)
