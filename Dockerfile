# Shared image for the research-env paper_search service and Temporal worker.
FROM python:3.11-slim

# WeasyPrint (render_pdf activity) needs these native libraries at runtime.
RUN apt-get update && apt-get install -y --no-install-recommends \
        libcairo2 \
        libpango-1.0-0 \
        libpangocairo-1.0-0 \
        libgdk-pixbuf-2.0-0 \
        libffi-dev \
        shared-mime-info \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install dependencies first for layer caching.
COPY pyproject.toml ./
RUN pip install --no-cache-dir --upgrade pip && pip install --no-cache-dir .

# Copy the application and reinstall so console scripts resolve.
COPY . .
RUN pip install --no-cache-dir --no-deps -e .

EXPOSE 8003

# Default to the paper search API; the worker service overrides command.
CMD ["research", "serve", "--host", "0.0.0.0", "--port", "8003"]
