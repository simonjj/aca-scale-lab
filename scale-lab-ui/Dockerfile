FROM python:3.12-slim

# Fix .NET/Bicep console encoding crash in slim images
ENV LANG=C.UTF-8
ENV LC_ALL=C.UTF-8
ENV DOTNET_SYSTEM_GLOBALIZATION_INVARIANT=1
ENV DOTNET_SYSTEM_CONSOLE_ALLOW_ANSI_COLOR_REDIRECTION=0

# Install uv
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

# Install Azure CLI + load extension + ICU libs for Bicep (needed for deployments and ALT)
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates gnupg lsb-release locales \
    && sed -i '/en_US.UTF-8/s/^# //g' /etc/locale.gen && locale-gen \
    && curl -sL https://aka.ms/InstallAzureCLIDeb | bash \
    && az extension add --name load --yes \
    && az bicep install \
    && apt-get clean && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install ALL Python dependencies (UI + harness) in one step
COPY requirements.txt ./requirements.txt
COPY scale-lab-ui/pyproject.toml ./scale-lab-ui/pyproject.toml
RUN pip install --no-cache-dir -r requirements.txt \
    && pip install --no-cache-dir fastapi 'uvicorn[standard]' jinja2 pyyaml httpx python-multipart \
       azure-identity azure-mgmt-resource azure-mgmt-appcontainers azure-mgmt-monitor azure-core

# Copy harness source
COPY src/ ./src/
COPY infrastructure/ ./infrastructure/
COPY load-tests/ ./load-tests/
COPY schemas/ ./schemas/
COPY templates/ ./templates/

# Copy UI app (ARG busts cache when static assets change)
ARG CACHE_BUST=1
COPY scale-lab-ui/app/ ./scale-lab-ui/app/

# Set PYTHONPATH so the CLI harness modules are importable
ENV PYTHONPATH=/app/src

EXPOSE 8080

CMD ["sh", "-c", "az login --identity --client-id ${AZURE_CLIENT_ID:-} --allow-no-subscriptions 2>/dev/null || true && uvicorn scale-lab-ui.app.main:app --host 0.0.0.0 --port 8080"]
