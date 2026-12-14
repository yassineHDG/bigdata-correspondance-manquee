"""Risk levels. Bounds validated by B for #44 and #42 (validation Oct 2024)."""

HIGH_MIN = 0.143  # frozen alert threshold, same value as config/thresholds.yaml
MEDIUM_MIN = 0.07


def level_of(score: float, high_min: float = HIGH_MIN) -> str:
    if score >= high_min:
        return "high"
    return "medium" if score >= MEDIUM_MIN else "low"


def score_range(level: str, high_min: float = HIGH_MIN) -> tuple[float, float | None]:
    """Half-open [low, high) score range of a level; high is None when unbounded."""
    return {"high": (high_min, None), "medium": (MEDIUM_MIN, high_min), "low": (0.0, MEDIUM_MIN)}[level]
