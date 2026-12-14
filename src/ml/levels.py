"""Risk levels from the calibrated score: high >= high, medium >= medium, low below."""

from pathlib import Path

import yaml
from pyspark.sql import functions as F

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"
LEVELS = ("high", "medium", "low")


def load_levels(levels_path=CONFIG_DIR / "levels.yaml", thresholds_path=CONFIG_DIR / "thresholds.yaml"):
    """Return (high, medium). The high bound has to be the frozen alert threshold."""
    levels = yaml.safe_load(Path(levels_path).read_text())
    threshold = yaml.safe_load(Path(thresholds_path).read_text())["threshold"]
    high, medium = float(levels["high"]), float(levels["medium"])
    if high != float(threshold):
        raise ValueError(f"levels high bound {high} differs from the frozen threshold {threshold}")
    if not 0 < medium < high:
        raise ValueError(f"levels need 0 < medium < high, got medium={medium}, high={high}")
    return high, medium


def level_column(high, medium, score="score"):
    """Spark column holding 'high', 'medium' or 'low'; a null score gives a null level."""
    return (F.when(F.col(score) >= F.lit(high), F.lit("high"))
            .when(F.col(score) >= F.lit(medium), F.lit("medium"))
            .when(F.col(score).isNotNull(), F.lit("low")))
