FROM python:3.11-slim

# System tools
RUN apt-get update && apt-get install -y --no-install-recommends \
    git \
    universal-ctags \
    && rm -rf /var/lib/apt/lists/*

# All packages in a single unified image — no role-specific images.
# Base packages + all role packages + scientific/CV/robotics packages.
RUN pip install --no-cache-dir \
    # --- Base (previously in ptc-sandbox) ---
    pyyaml toml \
    pytest ruff \
    requests \
    scipy numpy pandas \
    # --- Core analysis ---
    networkx tiktoken jedi \
    radon vulture coverage bandit cohesion \
    pyinstrument pympler unidiff \
    tree-sitter tree-sitter-python tree-sitter-javascript \
    gitpython pydriller \
    trafilatura html2text markdownify readability-lxml pypdf pdfplumber \
    rapidfuzz hypothesis memray big-o \
    beautifulsoup4 lxml \
    # --- Scientific/ML (robotics-CV) ---
    scikit-learn optuna \
    opencv-python-headless scikit-image \
    sympy filterpy control \
    shapely transforms3d \
    # --- Data processing / diffing ---
    deepdiff orjson tabulate feedparser \
    # --- Code quality (CLI tools) ---
    black isort autoflake pyflakes rope astroid \
    # --- Codebase graph & analysis ---
    ast-grep-py pyan3 griffe importlab \
    tree-sitter-typescript \
    # --- Research & content extraction ---
    pymupdf4llm selectolax extruct inscriptis \
    httpx tenacity nest-asyncio \
    tavily-python arxiv \
    # --- Common libraries agents may introspect with griffe ---
    pydantic \
    && pip uninstall -y chardet \
    && pip install --no-cache-dir --upgrade requests

# ptc_tools — composable codebase analysis library for agents
# Copy into /opt/ptc_pkg/ptc_tools/ so setuptools finds the package correctly
COPY ptc_tools/ /opt/ptc_pkg/ptc_tools/
COPY ptc_tools/pyproject.toml /opt/ptc_pkg/pyproject.toml
RUN pip install --no-cache-dir /opt/ptc_pkg/

# Create non-root user
RUN useradd -m -s /bin/bash ptcuser
USER ptcuser
ENV PATH="/home/ptcuser/.local/bin:$PATH"
WORKDIR /workspace

# No entrypoint — container kept alive with "sleep infinity"
# REPLs started via "docker exec" when needed
