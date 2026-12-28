FROM node:20-bookworm-slim

RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pip python3-venv && rm -rf /var/lib/apt/lists/*
RUN python3 -m pip install --no-cache-dir --break-system-packages uv==0.6.5
WORKDIR /task
COPY . .
RUN cd solution/frontend && npm ci --include=dev && npx playwright install --with-deps chromium
ENV PYTHON_BIN=python3.11
CMD ["bash", "scripts/verify_all.sh"]
