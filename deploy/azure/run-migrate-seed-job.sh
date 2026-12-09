#!/usr/bin/env bash
# SkillTwin-IR — Phase 19C.2: One-Shot Alembic Migration & Reference Seeding Job
# Runs `alembic upgrade head` and idempotent reference seed scripts on the Azure Postgres DB.
# Never migrates or modifies the local development database.
set -euo pipefail

: "${AZURE_RG:=rg-skilltwin-demo}"
: "${ACA_ENV_NAME:=cae-skilltwin-demo}"
: "${GHCR_OWNER:?GHCR_OWNER must be set (lowercase GitHub username/org)}"
: "${IMAGE_TAG:=phase19c}"
: "${DATABASE_URL:?DATABASE_URL must be set with ?sslmode=require}"

JOB_NAME="job-skilltwin-migrate-seed"
BACKEND_IMAGE="ghcr.io/${GHCR_OWNER}/skilltwin-ir-backend:${IMAGE_TAG}"

REGISTRY_ARGS=()
if [[ -n "${GHCR_READ_TOKEN:-}" ]]; then
  REGISTRY_ARGS+=(--registry-server ghcr.io --registry-username "$GHCR_OWNER" --registry-password "$GHCR_READ_TOKEN")
fi

SEED_CMD='alembic upgrade head && python -m app.seed && python -m app.seed_role_skills && python -m app.seed_dependencies && python -m app.seed_questions && python -m app.seed_coding && python -m app.seed_interview_questions'

echo "=== Creating/updating one-shot ACA migration & seed job ($JOB_NAME) ==="
if az containerapp job show --name "$JOB_NAME" --resource-group "$AZURE_RG" >/dev/null 2>&1; then
  if [[ -n "${GHCR_READ_TOKEN:-}" ]]; then
    az containerapp job registry set \
      --name "$JOB_NAME" \
      --resource-group "$AZURE_RG" \
      --server ghcr.io \
      --username "$GHCR_OWNER" \
      --password "$GHCR_READ_TOKEN" \
      -o none
  fi
  az containerapp job secret set \
    --name "$JOB_NAME" \
    --resource-group "$AZURE_RG" \
    --secrets "database-url=$DATABASE_URL" \
    -o none
  az containerapp job update \
    --name "$JOB_NAME" \
    --resource-group "$AZURE_RG" \
    --image "$BACKEND_IMAGE" \
    --command "/bin/sh" \
    --args "-c" "$SEED_CMD" \
    --set-env-vars "DATABASE_URL=secretref:database-url" "ENVIRONMENT=production" \
    -o none
else
  az containerapp job create \
    --name "$JOB_NAME" \
    --resource-group "$AZURE_RG" \
    --environment "$ACA_ENV_NAME" \
    --trigger-type Manual \
    --replica-timeout 600 \
    --replica-retry-limit 1 \
    --parallelism 1 \
    --replica-completion-count 1 \
    --image "$BACKEND_IMAGE" \
    --cpu 0.5 \
    --memory 1.0Gi \
    "${REGISTRY_ARGS[@]}" \
    --secrets "database-url=$DATABASE_URL" \
    --env-vars "DATABASE_URL=secretref:database-url" "ENVIRONMENT=production" \
    --command "/bin/sh" \
    --args "-c" "$SEED_CMD" \
    -o none
fi

echo "=== Starting one-shot migration & seed execution ==="
EXEC_NAME=$(az containerapp job start \
  --name "$JOB_NAME" \
  --resource-group "$AZURE_RG" \
  --query name -o tsv)

echo "Started execution: $EXEC_NAME"
for _ in $(seq 1 60); do
  STATUS=$(az containerapp job execution show \
    --name "$JOB_NAME" \
    --resource-group "$AZURE_RG" \
    --job-execution-name "$EXEC_NAME" \
    --query properties.status -o tsv)
  echo "  Status: $STATUS"
  if [[ "$STATUS" == "Succeeded" ]]; then
    echo "Migration and reference seeding succeeded."
    exit 0
  fi
  if [[ "$STATUS" == "Failed" ]]; then
    echo "ERROR: Migration/seed job failed. Inspect logs in Log Analytics / Portal." >&2
    exit 1
  fi
  sleep 10
done

echo "ERROR: Timed out waiting for migration/seed job." >&2
exit 1
