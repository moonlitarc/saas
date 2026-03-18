#!/usr/bin/env bash
# MoonLIT Arc — Production deployment script for Hostinger VPS
# Usage: ./scripts/deploy.sh
set -euo pipefail

APP_DIR="/opt/moonlit-arc"
COMPOSE_FILE="$APP_DIR/docker-compose.yml"
LOG_FILE="/var/log/moonlit-arc/deploy.log"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" | tee -a "$LOG_FILE"
}

# Ensure log directory exists
mkdir -p /var/log/moonlit-arc

log "Starting deployment..."

# 1. Pull latest code
log "Pulling latest code from main..."
cd "$APP_DIR"
git fetch origin main
git reset --hard origin/main

# 2. Verify .env exists
if [ ! -f "$APP_DIR/.env" ]; then
    log "ERROR: .env file not found. Copy .env.example and configure."
    exit 1
fi

# 3. Build and restart services
log "Building Docker images..."
docker compose -f "$COMPOSE_FILE" build --no-cache

log "Stopping existing services..."
docker compose -f "$COMPOSE_FILE" down

log "Starting services..."
docker compose -f "$COMPOSE_FILE" up -d

# 4. Wait for services to start
log "Waiting for services to start..."
sleep 15

# 5. Health check
HEALTH_URL="http://localhost:8000/health"
MAX_RETRIES=5
RETRY_COUNT=0

while [ $RETRY_COUNT -lt $MAX_RETRIES ]; do
    HTTP_CODE=$(curl -sf -o /dev/null -w "%{http_code}" "$HEALTH_URL" 2>/dev/null || echo "000")
    if [ "$HTTP_CODE" = "200" ]; then
        log "Health check passed. Deployment successful."
        break
    fi
    RETRY_COUNT=$((RETRY_COUNT + 1))
    log "Health check attempt $RETRY_COUNT/$MAX_RETRIES failed (HTTP $HTTP_CODE). Retrying in 5s..."
    sleep 5
done

if [ $RETRY_COUNT -eq $MAX_RETRIES ]; then
    log "ERROR: Health check failed after $MAX_RETRIES attempts."
    log "Rolling back to previous version..."
    docker compose -f "$COMPOSE_FILE" down
    git checkout HEAD~1
    docker compose -f "$COMPOSE_FILE" up -d
    log "Rollback complete. Previous version restored."
    exit 1
fi

# 6. Cleanup old images
log "Cleaning up unused Docker images..."
docker image prune -f

log "Deployment complete."
