#!/usr/bin/env bash
# Deploy Archetype Forge to Azure Container Apps. NOT RUN YET: needs the owner's Azure account.
# Assumes the shared mythic-lens environment and an Azure Container Registry exist. Review every value first.
#
#   RG=mythic-lens ENV=mythic-lens-env ACR=mythiclensacr APP=archetype-forge ./infra/deploy-azure.sh
#
# Then route /forge on the shared app's ingress (or front door) to this container app.
set -euo pipefail
: "${RG:?resource group}" "${ENV:?container apps environment}" "${ACR:?registry name}" "${APP:=archetype-forge}"
TAG="$(git rev-parse --short HEAD)"
IMAGE="$ACR.azurecr.io/$APP:$TAG"

az acr build --registry "$ACR" --image "$APP:$TAG" .

# The API key is a secret, never a plain env var. Cost cap: FORGE_DAILY_BUDGET_USD per replica, so cap replicas too.
az containerapp create --name "$APP" --resource-group "$RG" --environment "$ENV" \
  --image "$IMAGE" --registry-server "$ACR.azurecr.io" \
  --target-port 8000 --ingress external \
  --min-replicas 0 --max-replicas 1 \
  --secrets anthropic-key="${ANTHROPIC_API_KEY:?set ANTHROPIC_API_KEY in your shell}" \
  --env-vars ANTHROPIC_API_KEY=secretref:anthropic-key FORGE_DAILY_BUDGET_USD=5 \
             FORGE_GENERATOR_MODEL=claude-sonnet-5-5 FORGE_ANALYZER_MODEL=claude-opus-5-5
