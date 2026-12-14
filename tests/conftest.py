import os
import sys
from importlib import metadata
from pathlib import Path

# Make "src" importable when pytest runs from the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

# Spark reads --packages only when its JVM starts, so the first Spark session of the run decides
# whether Delta is on the classpath. Put Delta there whatever test runs first, so test order does
# not matter. PySpark 3.5 uses Scala 2.12. Set PYSPARK_SUBMIT_ARGS yourself to opt out.
try:
    _DELTA = f"io.delta:delta-spark_2.12:{metadata.version('delta-spark')}"
except metadata.PackageNotFoundError:
    _DELTA = None
if _DELTA:
    os.environ.setdefault("PYSPARK_SUBMIT_ARGS", f"--packages {_DELTA} pyspark-shell")
