FROM apache/superset:5.0.0
USER root
# The official image ships no PostgreSQL driver.
RUN uv pip install --python /app/.venv/bin/python psycopg2-binary==2.9.10
USER superset
