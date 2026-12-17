"""Hindcast validation metrics (IoU, F1, CSI, bias) against reference masks."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from prithvi_core.errors import ValidationError


@dataclass(frozen=True)
class ValidationMetrics:
    """Binary spatial skill metrics."""

    iou: float
    f1: float
    csi: float
    bias: float
    tp: int
    fp: int
    fn: int
    tn: int


def _flatten(mask: Sequence[Any]) -> list[int]:
    if not mask:
        return []
    if isinstance(mask[0], (list, tuple)):
        out: list[int] = []
        for row in mask:
            out.extend(1 if v else 0 for v in row)
        return out
    return [1 if v else 0 for v in mask]


class HindcastValidator:
    """Computes IoU, F1, CSI, and frequency bias for predicted vs reference masks."""

    def evaluate(
        self,
        predicted_mask: Sequence[Any],
        reference_mask: Sequence[Any],
    ) -> ValidationMetrics:
        pred = _flatten(predicted_mask)
        ref = _flatten(reference_mask)
        if len(pred) != len(ref):
            raise ValidationError(
                f"Mask length mismatch: predicted={len(pred)}, reference={len(ref)}"
            )

        tp = sum(1 for p, r in zip(pred, ref, strict=True) if p == 1 and r == 1)
        fp = sum(1 for p, r in zip(pred, ref, strict=True) if p == 1 and r == 0)
        fn = sum(1 for p, r in zip(pred, ref, strict=True) if p == 0 and r == 1)
        tn = sum(1 for p, r in zip(pred, ref, strict=True) if p == 0 and r == 0)

        denom_iou = tp + fp + fn
        iou = tp / denom_iou if denom_iou > 0 else 1.0
        csi = iou  # Critical Success Index == Threat Score == TP / (TP + FP + FN)

        denom_f1 = 2 * tp + fp + fn
        f1 = (2 * tp) / denom_f1 if denom_f1 > 0 else 1.0

        denom_bias = tp + fn
        bias = (tp + fp) / denom_bias if denom_bias > 0 else 1.0

        return ValidationMetrics(
            iou=round(iou, 4),
            f1=round(f1, 4),
            csi=round(csi, 4),
            bias=round(bias, 4),
            tp=tp,
            fp=fp,
            fn=fn,
            tn=tn,
        )
