"""Triage rules shared by the edge node and the cloud service.

Both tiers import from here so they cannot drift apart. They previously did:
the edge raised a local alert above 150 bpm while the cloud called anything
above 120 bpm urgent, so a reading of 130 was urgent in the cloud and silent
at the bedside — the one place a clinician would actually see it.

These are fixed clinical thresholds, not a model. They are deliberately simple
and are not a substitute for a medical device or clinical judgement.
"""

from dataclasses import dataclass

# Heart rate (bpm) at or above which a reading is urgent. The edge raises its
# local alert on exactly this rule, so the two tiers always agree.
URGENT_HR = 120
ELEVATED_HR = 100

# Lower triage level means higher acuity, following the usual 1-5 convention.
LEVEL_URGENT = 2
LEVEL_ELEVATED = 3
LEVEL_ROUTINE = 5


@dataclass(frozen=True)
class TriageDecision:
    level: int
    status: str
    message: str

    @property
    def is_critical(self) -> bool:
        """Whether this warrants an immediate alert at the bedside."""
        return self.level <= LEVEL_URGENT


def classify(heart_rate) -> TriageDecision:
    """Assign a triage level to a single heart-rate reading.

    A missing or non-numeric reading is treated as routine rather than raising,
    so one malformed message cannot take down the cloud subscriber.
    """
    try:
        hr = float(heart_rate)
    except (TypeError, ValueError):
        return TriageDecision(
            LEVEL_ROUTINE, "UNKNOWN", "No usable heart rate in this reading."
        )

    if hr >= URGENT_HR:
        return TriageDecision(
            LEVEL_URGENT,
            "URGENT",
            "Potential tachycardia detected. Assign to immediate triage.",
        )
    if hr >= ELEVATED_HR:
        return TriageDecision(
            LEVEL_ELEVATED,
            "STABLE-ELEVATED",
            "Elevated heart rate. Monitor trends for deterioration.",
        )
    return TriageDecision(
        LEVEL_ROUTINE, "NORMAL", "Vitals within expected range. Routine monitoring."
    )
