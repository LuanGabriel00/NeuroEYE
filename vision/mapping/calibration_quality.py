from dataclasses import dataclass, field
from typing import Callable, List

from gaze.iris_tracker import IrisSample

from .gaze_calibration import CalibrationFit, fit_calibration


@dataclass
class CalibrationQuality:
    holdout_error: float  # mean |predicted - actual| on held-out half, fit on the other half
    drift: float  # |mean signed residual in 2nd half - mean signed residual in 1st half|
    warnings: List[str] = field(default_factory=list)

    @property
    def is_reliable(self) -> bool:
        return not self.warnings


def assess_calibration_quality(
    iris_samples: List[IrisSample],
    object_position_fn: Callable[[float], float],
    holdout_error_threshold: float = 0.5,
    drift_threshold: float = 0.5,
) -> CalibrationQuality:
    """Checks whether a calibration segment looks internally consistent,
    using only the data already collected - no manual video review.

    Nothing here can prove the child was actually looking at the object
    (see research_notes/.../infant_calibration_literature.md and the final
    report in reports/ - no published method can, for this population).
    It only flags a segment that's *inconsistent with itself*, which is
    cheap evidence something went wrong partway through (attention
    lapsed, object tracking glitched, etc.) - the same offline-validation
    idea used in Capparini et al. 2023's calibration-adjustment method.

    Two checks, both on the same -1..1 position scale as object_position:
    - holdout: fit on each half of the segment, measure error against the
      *other* half. High error means the learned mapping doesn't
      generalize even within the same short recording.
    - drift: fit on the whole segment, compare the average signed
      residual between its first and second half. A shift suggests the
      relationship between iris offset and object position changed
      partway through (e.g. the child stopped following the object).
    """
    if len(iris_samples) < 4:
        return CalibrationQuality(
            holdout_error=float("nan"),
            drift=float("nan"),
            warnings=["amostras insuficientes para avaliar a qualidade da calibração (mínimo 4)"],
        )

    midpoint = len(iris_samples) // 2
    first_half, second_half = iris_samples[:midpoint], iris_samples[midpoint:]

    fit_on_first = fit_calibration(first_half, object_position_fn)
    fit_on_second = fit_calibration(second_half, object_position_fn)
    holdout_error = (
        _mean_abs_error(fit_on_first, second_half, object_position_fn)
        + _mean_abs_error(fit_on_second, first_half, object_position_fn)
    ) / 2.0

    full_fit = fit_calibration(iris_samples, object_position_fn)
    drift = abs(
        _mean_signed_residual(full_fit, second_half, object_position_fn)
        - _mean_signed_residual(full_fit, first_half, object_position_fn)
    )

    warnings = []
    if holdout_error > holdout_error_threshold:
        warnings.append(
            f"erro de validação cruzada alto ({holdout_error:.2f} > {holdout_error_threshold}): "
            "a calibração não generaliza bem dentro do próprio trecho"
        )
    if drift > drift_threshold:
        warnings.append(
            f"deriva alta entre a 1ª e a 2ª metade do trecho ({drift:.2f} > {drift_threshold}): "
            "pode indicar que a criança parou de seguir o objeto em algum ponto"
        )

    return CalibrationQuality(holdout_error=holdout_error, drift=drift, warnings=warnings)


def _mean_abs_error(
    fit: CalibrationFit, samples: List[IrisSample], object_position_fn: Callable[[float], float]
) -> float:
    errors = [abs(fit.predict(s.offset) - object_position_fn(s.time_seconds)) for s in samples]
    return sum(errors) / len(errors)


def _mean_signed_residual(
    fit: CalibrationFit, samples: List[IrisSample], object_position_fn: Callable[[float], float]
) -> float:
    residuals = [fit.predict(s.offset) - object_position_fn(s.time_seconds) for s in samples]
    return sum(residuals) / len(residuals)
