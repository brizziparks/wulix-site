FROM python:3.12-slim

WORKDIR /app

# Deps système minimaux
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libffi-dev curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements_nas.txt .
RUN pip install --no-cache-dir -r requirements_nas.txt

COPY . .
RUN mkdir -p /app/ui
COPY ecc_agents /root/.claude/plugins/cache/ecc/ecc/2.2.3/agents

EXPOSE 7777

CMD ["python", "aisatou_hud.py"]
