#!/usr/bin/env bash
# SkillTwin-IR — Phase 19C.2: Deploy Backend & Frontend to Azure Container Apps
# Usage:
#   Step A (deploy backend first): ./deploy-apps.sh backend
#   Step B (after building frontend GHCR image with backend URL): ./deploy-apps.sh frontend
set -euo pipefail

PHASE="${1:-all}"

: "${AZURE_RG:=rg-skilltwin-demo}"
: "${ACA_ENV_NAME:=cae-skilltwin-demo}"
: "${GHCR_OWNER:?GHCR_OWNER must be set (lowercase GitHub username/org)}"
: "${IMAGE_TAG:=phase19c}"
: "${DATABASE_URL:?DATABASE_URL must be set with ?sslmode=require}"
: "${JWT_SECRET:?JWT_SECRET must be set (32+ random bytes)}"
: "${AZURE_STORAGE_CONNECTION_STRING:?AZURE_STORAGE_CONNECTION_STRING must be set}"
: "${AZURE_STORAGE_CONTAINER_NAME:=resumes}"

BACKEND_APP="skilltwin-ir-backend"
FRONTEND_APP="skilltwin-ir-frontend"
BACKEND_IMAGE="ghcr.io/${GHCR_OWNER}/skilltwin-ir-backend:${IMAGE_TAG}"
FRONTEND_IMAGE="ghcr.io/${GHCR_OWNER}/skilltwin-ir-frontend:${IMAGE_TAG}"

REGISTRY_ARGS=()
if [[ -n "${GHCR_READ_TOKEN:-}" ]]; then
  REGISTRY_ARGS+=(--registry-server ghcr.io --registry-username "$GHCR_OWNER" --registry-password "$GHCR_READ_TOKEN")
fi

deploy_backend() {
  echo "=== Deploying Backend Container App ($BACKEND_APP, minReplicas=0) ==="
  if az containerapp show --name "$BACKEND_APP" --resource-group "$AZURE_RG" >/dev/null 2>&1; then
    if [[ -n "${GHCR_READ_TOKEN:-}" ]]; then
      az containerapp registry set \
        --name "$BACKEND_APP" \
        --resource-group "$AZURE_RG" \
        --server ghcr.io \
        --username "$GHCR_OWNER" \
        --password "$GHCR_READ_TOKEN" \
        -o none
    fi
    az containerapp secret set \
      --name "$BACKEND_APP" \
      --resource-group "$AZURE_RG" \
      --secrets \
        "database-url=$DATABASE_URL" \
        "jwt-secret=$JWT_SECRET" \
        "azure-storage-conn=$AZURE_STORAGE_CONNECTION_STRING" \
      -o none
    az containerapp update \
      --name "$BACKEND_APP" \
      --resource-group "$AZURE_RG" \
      --image "$BACKEND_IMAGE" \
      --min-replicas 0 \
      --max-replicas 1 \
      --set-env-vars \
        "DATABASE_URL=secretref:database-url" \
        "JWT_SECRET=secretref:jwt-secret" \
        "AZURE_STORAGE_CONNECTION_STRING=secretref:azure-storage-conn" \
        "AZURE_STORAGE_CONTAINER_NAME=$AZURE_STORAGE_CONTAINER_NAME" \
        "ENVIRONMENT=production" \
        "TRUSTED_PROXY_COUNT=1" \
        "ALLOW_LOCAL_STORAGE_IN_PRODUCTION=false" \
        "LLM_PROVIDER=${LLM_PROVIDER:-none}" \
        "AUTO_GENERATE_ON_SKILL_EVENT=${AUTO_GENERATE_ON_SKILL_EVENT:-false}" \
      -o none
  else
    az containerapp create \
      --name "$BACKEND_APP" \
      --resource-group "$AZURE_RG" \
      --environment "$ACA_ENV_NAME" \
      --image "$BACKEND_IMAGE" \
      --target-port 8000 \
      --ingress external \
      --min-replicas 0 \
      --max-replicas 1 \
      --cpu 0.5 \
      --memory 1.0Gi \
      "${REGISTRY_ARGS[@]}" \
      --secrets \
        "database-url=$DATABASE_URL" \
        "jwt-secret=$JWT_SECRET" \
        "azure-storage-conn=$AZURE_STORAGE_CONNECTION_STRING" \
      --env-vars \
        "DATABASE_URL=secretref:database-url" \
        "JWT_SECRET=secretref:jwt-secret" \
        "AZURE_STORAGE_CONNECTION_STRING=secretref:azure-storage-conn" \
        "AZURE_STORAGE_CONTAINER_NAME=$AZURE_STORAGE_CONTAINER_NAME" \
        "ENVIRONMENT=production" \
        "TRUSTED_PROXY_COUNT=1" \
        "ALLOW_LOCAL_STORAGE_IN_PRODUCTION=false" \
        "LLM_PROVIDER=${LLM_PROVIDER:-none}" \
        "AUTO_GENERATE_ON_SKILL_EVENT=${AUTO_GENERATE_ON_SKILL_EVENT:-false}" \
      -o none
  fi

  BACKEND_FQDN=$(az containerapp show \
    --name "$BACKEND_APP" \
    --resource-group "$AZURE_RG" \
    --query properties.configuration.ingress.fqdn -o tsv)

  echo "Backend URL: https://${BACKEND_FQDN}"
  echo "Next: Trigger GitHub Actions 'ghcr-publish.yml' (frontend) with next_public_api_url=https://${BACKEND_FQDN}"
}

deploy_frontend() {
  echo "=== Deploying Frontend Container App ($FRONTEND_APP, minReplicas=0) ==="
  if az containerapp show --name "$FRONTEND_APP" --resource-group "$AZURE_RG" >/dev/null 2>&1; then
    if [[ -n "${GHCR_READ_TOKEN:-}" ]]; then
      az containerapp registry set \
        --name "$FRONTEND_APP" \
        --resource-group "$AZURE_RG" \
        --server ghcr.io \
        --username "$GHCR_OWNER" \
        --password "$GHCR_READ_TOKEN" \
        -o none
    fi
    az containerapp update \
      --name "$FRONTEND_APP" \
      --resource-group "$AZURE_RG" \
      --image "$FRONTEND_IMAGE" \
      --min-replicas 0 \
      --max-replicas 1 \
      --set-env-vars "NODE_ENV=production" "PORT=3000" \
      -o none
  else
    az containerapp create \
      --name "$FRONTEND_APP" \
      --resource-group "$AZURE_RG" \
      --environment "$ACA_ENV_NAME" \
      --image "$FRONTEND_IMAGE" \
      --target-port 3000 \
      --ingress external \
      --min-replicas 0 \
      --max-replicas 1 \
      --cpu 0.5 \
      --memory 1.0Gi \
      "${REGISTRY_ARGS[@]}" \
      --env-vars "NODE_ENV=production" "PORT=3000" \
      -o none
  fi

  FRONTEND_FQDN=$(az containerapp show \
    --name "$FRONTEND_APP" \
    --resource-group "$AZURE_RG" \
    --query properties.configuration.ingress.fqdn -o tsv)
  FRONTEND_ORIGIN="https://${FRONTEND_FQDN}"

  echo "=== Updating Backend CORS & CSRF Origin to $FRONTEND_ORIGIN ==="
  az containerapp update \
    --name "$BACKEND_APP" \
    --resource-group "$AZURE_RG" \
    --set-env-vars \
      "FRONTEND_URL=$FRONTEND_ORIGIN" \
      "ALLOWED_ORIGINS=$FRONTEND_ORIGIN" \
    -o none

  echo "Frontend URL: $FRONTEND_ORIGIN"
}

case "$PHASE" in
  backend)
    deploy_backend
    ;;
  frontend)
    deploy_frontend
    ;;
  all)
    deploy_backend
    deploy_frontend
    ;;
  *)
    echo "Usage: $0 [backend|frontend|all]" >&2
    exit 1
    ;;
esac
