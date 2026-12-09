#!/usr/bin/env bash
# SkillTwin-IR — Phase 19C.2: Day-7 Full Azure Cleanup Script
# Deletes ONLY the dedicated demo Resource Group (rg-skilltwin-demo).
# Does NOT affect your local development PostgreSQL database, Docker volumes, or GitHub repo.
set -euo pipefail

EXPECTED_RG="rg-skilltwin-demo"
AZURE_RG="${AZURE_RG:-$EXPECTED_RG}"

if [[ -z "$AZURE_RG" || "$AZURE_RG" != "$EXPECTED_RG" ]]; then
  echo "ERROR: AZURE_RG must be exactly '$EXPECTED_RG' (got '${AZURE_RG:-<empty>}'). Refusing to delete." >&2
  exit 1
fi

echo "=== 1. Active Azure Subscription ==="
if ! az account show --query "{Name:name, ID:id, State:state}" -o table; then
  echo "ERROR: Unable to verify active Azure subscription. Aborting." >&2
  exit 1
fi

SUB_STATE=$(az account show --query state -o tsv)
if [[ "$SUB_STATE" != "Enabled" ]]; then
  echo "ERROR: Subscription state is '$SUB_STATE' (expected 'Enabled'). Aborting." >&2
  exit 1
fi

read -r -p "Confirm you want to delete '$EXPECTED_RG' in the subscription above? Type 'yes' to continue: " CONFIRM_SUB
if [[ "$CONFIRM_SUB" != "yes" ]]; then
  echo "Aborted by operator."
  exit 1
fi

echo ""
echo "=== 2. Resources in $EXPECTED_RG ==="
if [[ "$(az group exists --name "$EXPECTED_RG")" != "true" ]]; then
  echo "Resource group '$EXPECTED_RG' does not exist. Nothing to delete."
  exit 0
fi

az resource list --resource-group "$EXPECTED_RG" -o table

echo ""
read -r -p "FINAL CONFIRMATION: Type '$EXPECTED_RG' to permanently delete these resources: " CONFIRM_RG
if [[ "$CONFIRM_RG" != "$EXPECTED_RG" ]]; then
  echo "Confirmation mismatch. Aborted without deleting anything."
  exit 1
fi

echo "=== 3. Deleting Resource Group $EXPECTED_RG (waiting for completion) ==="
az group delete --name "$EXPECTED_RG" --yes

EXISTS_AFTER=$(az group exists --name "$EXPECTED_RG")
if [[ "$EXISTS_AFTER" != "false" ]]; then
  echo "ERROR: Resource group '$EXPECTED_RG' still exists after deletion (exists=$EXISTS_AFTER)." >&2
  exit 1
fi

echo "Verified: Resource group '$EXPECTED_RG' has been completely deleted."
