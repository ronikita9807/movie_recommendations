import os

# testcontainers' cleanup container (Ryuk) is flaky on Docker Desktop for macOS
# (socket mount / port publishing races). It only matters if the test process is
# killed: normally the Postgres container is stopped by the session fixture, and
# CI runners are disposable. Must be set before testcontainers is imported.
os.environ.setdefault("TESTCONTAINERS_RYUK_DISABLED", "true")
