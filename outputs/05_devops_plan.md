```Dockerfile
# Dockerfile
# Multi-stage build for the Todo FastAPI app
# - Builder stage installs Python dependencies into /opt/venv
# - Runtime stage uses a minimal python:3.11-slim image
# - Runs as a non-root user and exposes port 8000
# - HEALTHCHECK provided (no secrets in image)

####################################
# 1) Builder stage
####################################
FROM python:3.11-slim AS builder

# Avoid writing .pyc files and enable unbuffered logging
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# Install build deps
RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential gcc \
    && rm -rf /var/lib/apt/lists/*

# Create virtualenv and install dependencies
RUN python -m venv ${VIRTUAL_ENV}

# Copy dependency manifests
# Make sure your repository contains requirements.txt
COPY requirements.txt /tmp/requirements.txt

# Install runtime dependencies into virtualenv
RUN pip install --upgrade pip setuptools wheel \
    && pip install --prefix="${VIRTUAL_ENV}" -r /tmp/requirements.txt

####################################
# 2) Final runtime stage
####################################
FROM python:3.11-slim

# Create non-root user and app directory
ARG APP_USER=appuser
ARG APP_UID=1000
ARG APP_HOME=/app

RUN groupadd --gid ${APP_UID} ${APP_USER} \
    && useradd --uid ${APP_UID} --gid ${APP_UID} --create-home --home-dir ${APP_HOME} ${APP_USER} \
    && mkdir -p ${APP_HOME} \
    && chown -R ${APP_USER}:${APP_USER} ${APP_HOME}

WORKDIR ${APP_HOME}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    VIRTUAL_ENV=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

# Copy virtualenv from builder
COPY --from=builder /opt/venv /opt/venv

# Copy application code
COPY --chown=${APP_USER}:${APP_USER} . ${APP_HOME}

# Expose the app port (must match uvicorn port)
EXPOSE 8000

# Install small runtime deps (curl used by HEALTHCHECK)
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/*

# Ensure data directory is writable by non-root user (SQLite default file is ./todos.db)
# If using a mounted volume for DB in production, ensure it's writable.
RUN mkdir -p /data && chown -R ${APP_USER}:${APP_USER} /data

# Use a non-root user for security
USER ${APP_USER}

# Default environment variables (12-factor: configured via env in runtime)
# DATABASE_URL defaults to a local sqlite file inside the container's working directory.
# In production override DATABASE_URL to point to a managed DB or a mounted file
ENV DATABASE_URL="sqlite:///./todos.db"

# Healthcheck: small GET against /health to validate DB connectivity (curl is installed)
HEALTHCHECK --interval=30s --timeout=3s --retries=3 --start-period=10s \
  CMD curl -fsS --max-time 2 http://127.0.0.1:8000/health || exit 1

# Use uvicorn to serve the app. --proxy-headers is provided if running behind a proxy/load balancer.
ENTRYPOINT ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
```

```yaml
# .github/workflows/deploy.yml
# CI/CD pipeline:
# - Trigger: push to main
# - Stages: lint -> test (+coverage) -> build -> push to ACR -> deploy to Azure Container Apps
#
# Required secrets (examples):
# - AZURE_CLIENT_ID, AZURE_TENANT_ID, AZURE_CLIENT_SECRET, AZURE_SUBSCRIPTION_ID
# - ACR_NAME (e.g. myregistry), ACR_LOGIN_SERVER (e.g. myregistry.azurecr.io)
# - ACR_REPOSITORY (e.g. todo-app) or IMAGE_NAME
# - AZURE_RESOURCE_GROUP, CONTAINER_APP_NAME, CONTAINERAPPS_ENVIRONMENT
# - CODECOV_TOKEN (optional, for coverage upload)
#
# This workflow never hardcodes secrets. Configure the secrets in GitHub repository settings.

name: CI/CD - Lint Test Build Push Deploy

on:
  push:
    branches: [ main ]

env:
  PYTHON_VERSION: '3.11'
  IMAGE_TAG: ${{ github.sha }}
  # IMAGE will be resolved using secrets set in the repository
  IMAGE: ${{ secrets.ACR_LOGIN_SERVER }}/${{ secrets.ACR_REPOSITORY }}:${{ env.IMAGE_TAG }}

jobs:
  lint:
    name: Lint (ruff)
    runs-on: ubuntu-latest
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v4
        with:
          python-version: ${{ env.PYTHON_VERSION }}

      - name: Install ruff
        run: pip install ruff

      - name: Run linter
        run: ruff check .

  test:
    name: Tests & Coverage
    runs-on: ubuntu-latest
    needs: lint
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Setup Python
        uses: actions/setup-python@v4
        with:
          python-version: ${{ env.PYTHON_VERSION }}

      - name: Install test dependencies
        run: |
          python -m pip install --upgrade pip
          pip install -r requirements.txt
          pip install pytest pytest-cov
      - name: Run pytest with coverage
        run: |
          pytest --cov=./ --cov-report=xml --cov-report=term
      - name: Upload coverage to Codecov (optional)
        if: ${{ secrets.CODECOV_TOKEN != '' }}
        uses: codecov/codecov-action@v4
        with:
          token: ${{ secrets.CODECOV_TOKEN }}
          files: ./coverage.xml
          fail_ci_if_error: true

  build-and-push:
    name: Build image and push to ACR
    runs-on: ubuntu-latest
    needs: test
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v2

      - name: Azure Login (service principal)
        uses: azure/login@v1
        with:
          client-id: ${{ secrets.AZURE_CLIENT_ID }}
          tenant-id: ${{ secrets.AZURE_TENANT_ID }}
          subscription-id: ${{ secrets.AZURE_SUBSCRIPTION_ID }}
          client-secret: ${{ secrets.AZURE_CLIENT_SECRET }}

      - name: ACR Login (docker)
        run: |
          echo "Logging in to ACR: ${{ secrets.ACR_NAME }}"
          az acr login --name "${{ secrets.ACR_NAME }}"

      - name: Build Docker image
        run: |
          docker build --pull -t "${IMAGE}" .

      - name: Push Docker image to ACR
        run: |
          docker push "${IMAGE}"

  deploy:
    name: Deploy to Azure Container Apps
    runs-on: ubuntu-latest
    needs: build-and-push
    steps:
      - name: Checkout
        uses: actions/checkout@v4

      - name: Azure Login (service principal)
        uses: azure/login@v1
        with:
          client-id: ${{ secrets.AZURE_CLIENT_ID }}
          tenant-id: ${{ secrets.AZURE_TENANT_ID }}
          subscription-id: ${{ secrets.AZURE_SUBSCRIPTION_ID }}
          client-secret: ${{ secrets.AZURE_CLIENT_SECRET }}

      - name: Deploy container app (create/update)
        env:
          IMAGE: ${{ env.IMAGE }}
        run: |
          set -euo pipefail
          echo "Deploying image: $IMAGE to Container App: ${{ secrets.CONTAINER_APP_NAME }} (rg: ${{ secrets.AZURE_RESOURCE_GROUP }})"

          # Attempt to update the Container App image (idempotent). If update fails because the app doesn't exist, create it.
          if az containerapp show --name "${{ secrets.CONTAINER_APP_NAME }}" --resource-group "${{ secrets.AZURE_RESOURCE_GROUP }}" >/dev/null 2>&1; then
            az containerapp update \
              --name "${{ secrets.CONTAINER_APP_NAME }}" \
              --resource-group "${{ secrets.AZURE_RESOURCE_GROUP }}" \
              --image "$IMAGE" \
              --ingress 'external' \
              --target-port 8000 \
              --environment "${{ secrets.CONTAINERAPPS_ENVIRONMENT }}"
          else
            # Create the container app using the ACR image. Adjust CPU/memory/scale rules via CLI or use a manifest.
            az containerapp create \
              --name "${{ secrets.CONTAINER_APP_NAME }}" \
              --resource-group "${{ secrets.AZURE_RESOURCE_GROUP }}" \
              --environment "${{ secrets.CONTAINERAPPS_ENVIRONMENT }}" \
              --image "$IMAGE" \
              --ingress 'external' \
              --target-port 8000 \
              --min-replicas 1 \
              --max-replicas 5 \
              --cpu 0.25 \
              --memory 0.5Gi
          fi

      - name: Post-deploy status
        run: |
          az containerapp show --name "${{ secrets.CONTAINER_APP_NAME }}" --resource-group "${{ secrets.AZURE_RESOURCE_GROUP }}" --query "{name:name, latestRevisionFqdn:properties.configuration.ingress.fqdn, image:properties.template.containers[0].image}" -o json
```

```yaml
# azure-containerapp-manifest.yaml
# Azure Container Apps YAML manifest (use with `az containerapp create --resource-group <rg> --yaml azure-containerapp-manifest.yaml`)
#
# Notes:
# - IMAGE_PLACEHOLDER must be replaced with your ACR image (e.g. myregistry.azurecr.io/todo-app:sha)
# - Secrets can reference Key Vault (see notes) or be created separately and referenced via secretRef
# - Resource limits, ingress and scaling rules are defined below
#
properties:
  environmentId: "/subscriptions/<SUBSCRIPTION_ID>/resourceGroups/<RG>/providers/Microsoft.App/managedEnvironments/<ENVIRONMENT_NAME>" # replace or omit and pass --environment via CLI
  configuration:
    # Optionally specify ACR registry credentials here. If ACR is in same subscription and Container App environment has proper identity, this can be omitted.
    # registries:
    #  - server: "<ACR_LOGIN_SERVER>"
    #    username: "<ACR_USERNAME>"
    #    password: "<ACR_PASSWORD>"
  template:
    containers:
      - name: todo
        image: IMAGE_PLACEHOLDER
        resources:
          cpu: 0.25      # CPU units
          memory: 0.5Gi  # Memory
        env:
          # 12-factor: all config via environment variables
          # DATABASE_URL is referenced as a secret (secretRef). Create the secret in the Container App
          - name: DATABASE_URL
            secretRef: DATABASE_URL_SECRET
          # Example of a plain env var (non-sensitive)
          - name: APP_ENV
            value: "production"
    scale:
      minReplicas: 1
      maxReplicas: 5
      rules:
        - name: http-scale
          http:
            metadata:
              concurrentRequests: "50"  # scale out when concurrent requests exceed threshold
    revisionSuffix: current
  # Top-level secrets used by the container template. You can populate these with:
  # 1) direct values (not recommended for prod)
  # 2) Key Vault references (see notes) - preferred for production secrets
  secrets:
    - name: DATABASE_URL_SECRET
      # For production: reference Key Vault - replace VAULT_NAME and SECRET_NAME accordingly.
      # The string below is an ARM-style Key Vault reference. If you deploy with `az containerapp create --yaml`,
      # the reference will instruct ARM to resolve the secret from Key Vault (the Container App must have identity + Key Vault access).
      # Example:
      # value: "@Microsoft.KeyVault(VaultName=my-kv;SecretName=DATABASE_URL)"
      value: "@Microsoft.KeyVault(VaultName=<KEY_VAULT_NAME>;SecretName=<DATABASE_URL_SECRET_NAME>)"
  ingress:
    external: true
    targetPort: 8000
    transport: "Auto"
    traffic:
      - revisionName: current
        weight: 100
```

```markdown
# DEPLOYMENT NOTES

These notes explain the required Azure resources, recommended secret management approach, and monitoring recommendations. They also map the GitHub Actions secrets referenced in the pipeline.

1) Required Azure Resources
- Resource Group
  - A logical container for your resources.

- Azure Container Apps Environment (Managed Environment)
  - A Container Apps environment backing the container workloads.
  - Requires a Log Analytics workspace (created automatically by `az containerapp env create` or can be precreated).

- Azure Container Registry (ACR)
  - Stores container images.
  - Recommended: enable admin user or use Azure AD authentication. In CI we use `az acr login` via service principal.

- Azure Container App
  - The runtime resource. Can be created/updated with the YAML manifest above or via az CLI.

- Azure Key Vault (recommended)
  - Securely store DATABASE_URL and any other secrets (DB credentials, API keys, etc).

- Azure AD Service Principal (for CI)
  - Create a service principal with enough permissions to push images to ACR and manage Container Apps:
    - At minimum: "AcrPush" role on the ACR (for CI image push).
    - Contributor or appropriate specific rights on the resource group to create/update Container Apps.
  - Use the service principal credentials as GitHub secrets for the azure/login action.

2) GitHub Secrets (expected by the provided workflow)
- AZURE_CLIENT_ID — Service principal client id
- AZURE_CLIENT_SECRET — Service principal client secret
- AZURE_TENANT_ID — Azure tenant id
- AZURE_SUBSCRIPTION_ID — Subscription id
- ACR_NAME — ACR resource name (used by `az acr login`)
- ACR_LOGIN_SERVER — e.g. myregistry.azurecr.io
- ACR_REPOSITORY — repository/image name (e.g. todo-app)
- AZURE_RESOURCE_GROUP — resource group for Container App
- CONTAINER_APP_NAME — name of the Container App
- CONTAINERAPPS_ENVIRONMENT — Container Apps environment name (managed environment)
- CODECOV_TOKEN — optional (for coverage upload)

3) Secret management (recommended approach)
- Store runtime secrets (DATABASE_URL, any DB credentials, third-party API keys) in Azure Key Vault.
- Configure the Container App to use a system-assigned or user-assigned managed identity:
  - Grant the managed identity "Get" permission for secrets in the Key Vault (via Access Policies or Azure RBAC for Secrets).
  - Use Key Vault references in the Container App manifest (see azure-containerapp-manifest.yaml). Example:
    - In manifest secrets:
      value: "@Microsoft.KeyVault(VaultName=MY_VAULT;SecretName=DATABASE_URL)"
  - The container app will resolve secrets at deployment/runtime without embedding secrets into environment variables in CI.
- For CI (GitHub Actions), use a short-lived service principal with least privilege. Do not embed secrets in code or Docker images.

4) Database considerations
- The application defaults to a local SQLite file (DATABASE_URL=sqlite:///./todos.db). For production:
  - Prefer a managed relational DB (Azure Database for PostgreSQL/MySQL or Azure SQL).
  - Update DATABASE_URL to a production-grade connection string.
  - Use migrations (Alembic) for schema changes; the app's automatic create_all() is OK for dev and simple deployments only.

5) Networking / Image access
- If ACR and Container App are in same subscription and resource group, Container Apps can access ACR using the Azure-managed identity or via service principal. Ensure the Container App environment has permissions (or add registry credentials under `configuration.registries` in manifest).
- Public ingress is enabled in the manifest (external: true). Use a private environment or restrict ingress as needed.

6) Monitoring & Observability (recommendations)
- Log Analytics / Azure Monitor
  - Container Apps integrates with a Log Analytics workspace. Use this to collect stdout/stderr logs and platform telemetry.
  - Query logs using Azure Monitor Logs (Kusto).
- Alerts
  - Create alerts for:
    - CrashLoop / container restarts
    - High CPU/memory usage
    - Failed health probes or 5xx error rate increase
- Structured logging & correlation
  - The app already emits JSON-like logs with timestamps and supports X-Request-ID. Propagate a request-id for tracing across services.
- Tracing & metrics
  - Consider adding OpenTelemetry tracing (export to Azure Monitor/ Application Insights) if you need distributed tracing.
- Health checks & readiness
  - Container Apps uses the container image health; the Dockerfile includes a /health healthcheck. Container Apps will use the application ingress and platform readiness. Keep /health lightweight.

7) Scaling
- The manifest config uses:
  - minReplicas: 1
  - maxReplicas: 5
  - HTTP-based scaling rule: concurrentRequests threshold (50)
- Tune CPU/memory and scaling thresholds according to observed load and SQLite limitations. For real concurrency, migrate to PostgreSQL to avoid SQLite file locking.

8) CI/CD notes & best practices
- 12-factor compliance:
  - Configuration (DATABASE_URL, secrets, etc.) are environment variables and should not be committed to source control.
  - Logs are written to stdout/stderr (consumed by container platform).
- Do not bake secrets into Docker images or repo.
- Use ephemeral CI credentials and rotate/regenerate service principal secrets periodically.

9) Quick commands (examples)
- Build image locally:
  docker build -t myregistry.azurecr.io/todo-app:latest .
- Push (after az acr login):
  docker push myregistry.azurecr.io/todo-app:latest
- Deploy using az CLI (example update if app exists):
  az login --service-principal -u <client-id> -p <client-secret> --tenant <tenant-id>
  az acr login --name <ACR_NAME>
  az containerapp update --name <CONTAINER_APP_NAME> --resource-group <RG> --image myregistry.azurecr.io/todo-app:latest

10) Additional recommendations
- Use a managed relational DB for production (Postgres) rather than SQLite.
- Add automated migration support (Alembic).
- Add end-to-end integration tests that run against a staging environment (optional).
- Use GitHub Environments / required reviewers for main branch to protect production deployment.

If you want, I can:
- Provide a sample requirements.txt matching the app (fastapi, uvicorn, sqlalchemy, pydantic, pytest, pytest-cov).
- Provide a small Azure CLI script that creates the Container Apps environment, ACR, and assigns roles required by the CI service principal.
- Provide an example `az ad sp create-for-rbac` command and minimal role assignments for CI.
```