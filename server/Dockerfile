FROM python:3.11-slim

# System tools needed by all roles
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    && rm -rf /var/lib/apt/lists/*

# Base packages: only what EVERY role needs (~minimal)
# Role-specific packages installed at runtime via pip
RUN pip install --no-cache-dir \
    pyyaml toml \
    pytest ruff \
    requests \
    scipy numpy pandas

# Create non-root user
RUN useradd -m -s /bin/bash ptcuser
USER ptcuser
ENV PATH="/home/ptcuser/.local/bin:$PATH"
WORKDIR /workspace

# No entrypoint — container kept alive with "sleep infinity"
# REPLs started via "docker exec" when needed
