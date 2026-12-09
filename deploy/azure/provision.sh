#!/usr/bin/env bash
# SkillTwin-IR — Phase 19C.2: Provision Azure Base Resources (Central India, 7-Day Demo)
# Run inside Azure Cloud Shell (https://shell.azure.com) AFTER verifying Student credit balance.
# Never commit real secrets; export variables from an untracked local file or interactively.
set -euo pipefail

: "${AZURE_RG:=rg-skilltwin-demo}"
: "${AZURE_LOCATION:=centralindia}"
: "${ACA_ENV_NAME:=cae-skilltwin-demo}"
: "${LAW_NAME:=law-skilltwin-demo}"
: "${PG_SERVER_NAME:?PG_SERVER_NAME must be set (globally unique)}"
: "${PG_ADMIN_USER:=skilltwin_admin}"
: "${PG_ADMIN_PASSWORD:?PG_ADMIN_PASSWORD must be set}"
: "${PG_DB_NAME:=skilltwin_prod}"
: "${STORAGE_ACCOUNT_NAME:?STORAGE_ACCOUNT_NAME must be set (3-24 lowercase alphanumeric)}"
: "${AZURE_STORAGE_CONTAINER_NAME:=resumes}"

echo "=== 1. Verifying active Azure subscription ==="
az account show --query "{Name:name, State:state}" -o table

echo "=== 2. Registering required resource providers ==="
for ns in Microsoft.App Microsoft.DBforPostgreSQL Microsoft.Storage Microsoft.OperationalInsights; do
  az provider register --namespace "$ns" --wait >/dev/null
  echo "  Registered: $ns"
done

echo "=== 3. Checking Standard_B1ms (PostgreSQL 15) availability in $AZURE_LOCATION (fail-fast) ==="
B1MS_CHECK=$(az postgres flexible-server list-skus --location "$AZURE_LOCATION" \
  --query "[].supportedFlexibleServerEditions[?name=='Burstable'].supportedServerVersions[?name=='15'].supportedSkus[?name=='Standard_B1ms'].name" \
  -o tsv)

if [[ -z "$B1MS_CHECK" ]] || ! echo "$B1MS_CHECK" | grep -qx "Standard_B1ms"; then
  echo "ERROR: Standard_B1ms (PostgreSQL 15) is not available in '$AZURE_LOCATION' for this subscription. Aborting before creating resources." >&2
  exit 1
fi
echo "  Verified: Standard_B1ms (PostgreSQL 15) is available in $AZURE_LOCATION."

echo "=== 4. Creating Resource Group ($AZURE_RG in $AZURE_LOCATION) ==="
az group create --name "$AZURE_RG" --location "$AZURE_LOCATION" -o table

echo "=== 5. Creating Private Azure Blob Storage ($STORAGE_ACCOUNT_NAME) ==="
az storage account create \
  --name "$STORAGE_ACCOUNT_NAME" \
  --resource-group "$AZURE_RG" \
  --location "$AZURE_LOCATION" \
  --sku Standard_LRS \
  --kind StorageV2 \
  --access-tier Hot \
  --https-only true \
  --min-tls-version TLS1_2 \
  --allow-blob-public-access false \
  -o none

STORAGE_CONN=$(az storage account show-connection-string \
  --name "$STORAGE_ACCOUNT_NAME" \
  --resource-group "$AZURE_RG" \
  --query connectionString -o tsv)

az storage container create \
  --name "$AZURE_STORAGE_CONTAINER_NAME" \
  --connection-string "$STORAGE_CONN" \
  --public-access off \
  -o none
echo "  Private container '$AZURE_STORAGE_CONTAINER_NAME' ready."

echo "=== 6. Creating PostgreSQL 15 Flexible Server ($PG_SERVER_NAME, Standard_B1ms) ==="
# Note: --public-access 0.0.0.0 enables "Allow access from Azure services" only (not 0.0.0.0-255.255.255.255).
az postgres flexible-server create \
  --resource-group "$AZURE_RG" \
  --name "$PG_SERVER_NAME" \
  --location "$AZURE_LOCATION" \
  --admin-user "$PG_ADMIN_USER" \
  --admin-password "$PG_ADMIN_PASSWORD" \
  --sku-name Standard_B1ms \
  --tier Burstable \
  --version 15 \
  --storage-size 32 \
  --backup-retention 7 \
  --public-access 0.0.0.0 \
  --yes \
  -o none

az postgres flexible-server db create \
  --resource-group "$AZURE_RG" \
  --server-name "$PG_SERVER_NAME" \
  --database-name "$PG_DB_NAME" \
  -o none
echo "  Database '$PG_DB_NAME' created with TLS required."

echo "=== 7. Creating Log Analytics Workspace & Container Apps Environment ==="
az monitor log-analytics workspace create \
  --resource-group "$AZURE_RG" \
  --workspace-name "$LAW_NAME" \
  --location "$AZURE_LOCATION" \
  --retention-time 30 \
  -o none

LAW_ID=$(az monitor log-analytics workspace show \
  --resource-group "$AZURE_RG" \
  --workspace-name "$LAW_NAME" \
  --query customerId -o tsv)
LAW_KEY=$(az monitor log-analytics workspace get-shared-keys \
  --resource-group "$AZURE_RG" \
  --workspace-name "$LAW_NAME" \
  --query primarySharedKey -o tsv)

az containerapp env create \
  --name "$ACA_ENV_NAME" \
  --resource-group "$AZURE_RG" \
  --location "$AZURE_LOCATION" \
  --logs-workspace-id "$LAW_ID" \
  --logs-workspace-key "$LAW_KEY" \
  -o none

echo ""
echo "=== Provisioning complete ==="
echo "Export these in your Cloud Shell session (without printing values) before running migrate/deploy:"
echo '  export AZURE_STORAGE_CONNECTION_STRING=$(az storage account show-connection-string --name "$STORAGE_ACCOUNT_NAME" --resource-group "$AZURE_RG" --query connectionString -o tsv)'
echo '  export DATABASE_URL="postgresql+psycopg2://${PG_ADMIN_USER}:${PG_ADMIN_PASSWORD}@${PG_SERVER_NAME}.postgres.database.azure.com:5432/${PG_DB_NAME}?sslmode=require"'
