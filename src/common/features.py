"""Public interface for the point-in-time features shared by batch and streaming."""

from pyspark.sql import DataFrame


def compute_connection_features(
    connections: DataFrame,
    flights: DataFrame,
    history_facts: DataFrame,
    *,
    max_metar_age_min: float,
) -> DataFrame:
    """Return one feature row per admissible connection using only facts known before T.

    Connections supply schedule fields and flight keys. Flights supply the scoped
    leg context, previous-flight references and latest METAR reports before T.
    History facts carry an explicit UTC availability time, including for cancellations.
    Both paths use the same inputs, METAR age limit and CONNECTION_FEATURES_SCHEMA.
    See docs/interface-features.md for the input projections and missing-value rules.
    """
    raise NotImplementedError("Implement the shared feature calculations in a subsequent lot")
