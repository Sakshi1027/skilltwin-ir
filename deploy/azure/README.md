# SkillTwin-IR — Phase 19C.2 Azure 7-Day Demo Deployment Guide (`centralindia`)

> **Architecture Summary:**
> - **Region:** `centralindia`
> - **Compute:** Azure Container Apps (`Consumption`, `minReplicas=0`, `maxReplicas=1`)
> - **Registry:** GitHub Container Registry (`ghcr.io`)
> - **Database:** Azure Database for PostgreSQL Flexible Server (`Standard_B1ms`, PG 15, TLS required)
> - **Resume Storage:** Azure Blob Storage (`Standard_LRS`, private `resumes` container)
> - **Coding Sandbox:** Disabled and fail-closed (`sandbox_available: false`)

---

## 1. Prerequisites (Before Running Any Script)

1. **Check Student Credit & Expiry:** Open [Azure Portal → Education](https://portal.azure.com) and confirm active credit balance and expiration date.
2. **Use Azure Cloud Shell (`https://shell.azure.com`):** Recommended because local Windows proxy CAs can block `az` CLI TLS calls.
3. **Verify `B1ms` Availability in `centralindia`:** `provision.sh` runs `az postgres flexible-server list-skus --location centralindia` automatically before creating the server.
4. **Never Touch Local Dev DB:** All commands target Azure resources in `rg-skilltwin-demo`. Never run `docker compose down -v` locally.

---

## 2. Required Secrets & Environment Variables

See [`.env.azure.example`](./.env.azure.example) for the complete template. **Never commit real secrets to Git.**

| Secret / Variable | Purpose | How to Supply |
| :--- | :--- | :--- |
| `PG_ADMIN_PASSWORD` | PostgreSQL admin password | Export in Cloud Shell before `provision.sh` |
| `DATABASE_URL` | `postgresql+psycopg2://...?sslmode=require` | Stored as ACA Secret `database-url` |
| `JWT_SECRET` | HS256 JWT signing key (`openssl rand -hex 32`) | Stored as ACA Secret `jwt-secret` |
| `AZURE_STORAGE_CONNECTION_STRING` | Private Blob Storage connection string | Stored as ACA Secret `azure-storage-conn` |
| `GHCR_READ_TOKEN` | GitHub PAT (`read:packages`) if GHCR is private | Passed to ACA `--registry-password` |
| `TRUSTED_PROXY_COUNT` | Set to `1` for ACA Envoy proxy | ACA env var on backend |
| `FRONTEND_URL` / `ALLOWED_ORIGINS` | Exact `https://<frontend-fqdn>` | Set after frontend deploy (CORS + CSRF Origin) |
| `NEXT_PUBLIC_API_URL` | Exact `https://<backend-fqdn>` | Build arg in `ghcr-publish.yml` for frontend image |

---

## 3. Exact Deployment Sequence (When Approved)

1. **Provision Azure Base Resources (Cloud Shell):**
   ```bash
   export PG_SERVER_NAME="pg-skilltwin-demo-<unique>"
   export PG_ADMIN_PASSWORD="<strong-password>"
   export STORAGE_ACCOUNT_NAME="stskilltwindemo<unique>"
   ./deploy/azure/provision.sh
   ```
2. **Publish Backend Image to GHCR:**
   - In GitHub Actions, manually run **`Publish Container Images to GHCR (Manual)`** (`ghcr-publish.yml`) on branch `phase-19b-auth-storage` with `build_target=backend`, `image_tag=phase19c`.
3. **Run One-Shot Alembic Migration & Reference Seeding Job:**
   ```bash
   export GHCR_OWNER="<your-github-username>"
   export DATABASE_URL="postgresql+psycopg2://${PG_ADMIN_USER}:${PG_ADMIN_PASSWORD}@${PG_SERVER_NAME}.postgres.database.azure.com:5432/skilltwin_prod?sslmode=require"
   ./deploy/azure/run-migrate-seed-job.sh
   ```
   This runs `alembic upgrade head` (to `c3d4e5f6a7b8`) and all 6 idempotent reference seed scripts (`seed`, `seed_role_skills`, `seed_dependencies`, `seed_questions`, `seed_coding`, `seed_interview_questions`) **without copying any local personal data**.
4. **Deploy Backend ACA & Copy Backend URL:**
   ```bash
   export JWT_SECRET="$(openssl rand -hex 32)"
   export AZURE_STORAGE_CONNECTION_STRING="$(az storage account show-connection-string --name "$STORAGE_ACCOUNT_NAME" --resource-group rg-skilltwin-demo --query connectionString -o tsv)"
   ./deploy/azure/deploy-apps.sh backend
   ```
5. **Publish Frontend Image to GHCR (with Backend HTTPS URL):**
   - Run `ghcr-publish.yml` with `build_target=frontend`, `image_tag=phase19c`, and `next_public_api_url=https://<backend-fqdn>`.
6. **Deploy Frontend ACA & Configure CORS/CSRF Origins:**
   ```bash
   ./deploy/azure/deploy-apps.sh frontend
   ```
7. **Create a Fresh Demo User:**
   - Open `https://<frontend-fqdn>/onboarding` (or `POST https://<backend-fqdn>/auth/register`) to register a fresh demo student account with Argon2id password hashing.

---

## 4. Security Checklist

- [ ] `ENVIRONMENT=production` verified (rejects `X-User-ID` with `401`).
- [ ] `JWT_SECRET` is a strong random secret stored in ACA Secrets (never in Git).
- [ ] `DATABASE_URL` enforces `?sslmode=require` and Postgres firewall is Azure-services-only.
- [ ] Blob Storage container `resumes` has `--public-access off` and `--allow-blob-public-access false`.
- [ ] `TRUSTED_PROXY_COUNT=1` and `FRONTEND_URL`/`ALLOWED_ORIGINS` match exact frontend HTTPS origin.
- [ ] Coding sandbox returns `sandbox_available: false` (no Docker socket, no host fallback).

---

## 5. Day-7 Cleanup Procedure

Run `./deploy/azure/cleanup.sh` (or `az group delete --name rg-skilltwin-demo --yes --no-wait`), then verify `az group exists --name rg-skilltwin-demo` returns `false`.
