# 🐳 Docker Deployment Guide

## Quick Start

### 1. Build and run with Docker Compose (recommended)

```bash
# Build and start UI mode (http://localhost:8080)
docker-compose up -d

# View logs
docker-compose logs -f

# Stop
docker-compose down
```

### 2. Run single cycle (CLI mode)

```bash
# Run one arbitrage cycle and exit
docker-compose run --rm funding-bot-cli

# View results
cat data/signals/current.csv
```

### 3. Run pre-flight checks

```bash
# Check environment before startup
docker-compose run --rm funding-bot-check
```

---

## Docker Commands

### Build image manually

```bash
docker build -t funding-arbitrage-bot .
```

### Run container directly

```bash
# UI mode
docker run -d \
  --name funding-bot \
  -p 8080:8080 \
  -v $(pwd)/config:/app/config \
  -v $(pwd)/data:/app/data \
  -v $(pwd)/logs:/app/logs \
  funding-arbitrage-bot

# CLI mode (one cycle)
docker run --rm \
  -v $(pwd)/config:/app/config \
  -v $(pwd)/data:/app/data \
  funding-arbitrage-bot \
  python main.py --run-once
```

---

## Configuration

### Environment Variables

Create `.env` file in project root:

```bash
# Telegram notifications (optional)
TELEGRAM_BOT_TOKEN=your_bot_token
TELEGRAM_CHAT_ID=your_chat_id

# Email notifications (optional)
EMAIL_ENABLED=false
EMAIL_SMTP_SERVER=smtp.gmail.com
EMAIL_SMTP_PORT=587
EMAIL_SENDER=your_email@gmail.com
EMAIL_PASSWORD=your_app_password
EMAIL_RECIPIENT=recipient@example.com
```

### Volume Mapping

| Host Path | Container Path | Purpose |
|-----------|----------------|---------|
| `./config` | `/app/config` | Exchange configs, alerts |
| `./data` | `/app/data` | Signals CSV export |
| `./logs` | `/app/logs` | Application logs |

---

## Pre-flight Checks

The container includes automated checks for:

✅ Python version (>= 3.11)  
✅ All Python dependencies installed  
✅ Configuration files exist  
✅ Required directories writable  
✅ API credentials configured  

Run checks before starting:

```bash
docker-compose run --rm funding-bot-check
```

**Example output:**

```
============================================================
Python Environment
============================================================
✅ Python Version: 3.11.6 (required >= 3.11)
✅ pydantic: Installed (2.5.0)
✅ pandas: Installed (2.1.3)
...

============================================================
Summary
============================================================
Total checks: 15
Passed: 15
Failed: 0

✅ All pre-flight checks PASSED
Ready to start the application!
```

---

## Health Checks

Container includes health check:

```yaml
test: ["CMD", "python", "-c", "urllib.request.urlopen('http://localhost:8080/', timeout=5)"]
interval: 30s
timeout: 10s
retries: 3
start_period: 10s
```

Check container health:

```bash
docker-compose ps
docker inspect funding-bot --format='{{.State.Health.Status}}'
```

---

## Resource Limits

Container has resource limits configured:

- **CPU**: 0.5 - 2.0 cores
- **Memory**: 256MB - 1GB

Adjust in `docker-compose.yml` if needed:

```yaml
deploy:
  resources:
    limits:
      cpus: '2.0'
      memory: 1G
    reservations:
      cpus: '0.5'
      memory: 256M
```

---

## Troubleshooting

### Container won't start

```bash
# Check logs
docker-compose logs funding-bot

# Run pre-flight checks
docker-compose run --rm funding-bot-check
```

### Configuration not loading

```bash
# Verify config files exist
ls -la config/

# Check permissions
docker-compose exec funding-bot ls -la /app/config/
```

### Port already in use

```bash
# Change port mapping in docker-compose.yml
ports:
  - "8081:8080"  # Use port 8081 instead
```

### Container crashes

```bash
# Check resource usage
docker stats funding-bot

# Increase memory limits in docker-compose.yml
```

---

## Multi-stage Build

Dockerfile uses multi-stage build for optimized image size:

**Stage 1: Builder**
- Installs all dependencies with Poetry
- ~500MB

**Stage 2: Final**
- Copies only required packages
- ~300MB final image

```dockerfile
FROM python:3.11-slim AS builder
# Install dependencies...

FROM python:3.11-slim AS final
# Copy from builder, add app code...
```

---

## Security

- ✅ Non-root user (`arbitrage`)
- ✅ Read-only filesystem where possible
- ✅ No secrets in image (use environment variables)
- ✅ Health checks enabled
- ✅ Resource limits configured

---

## Development Mode

For development with hot reload:

```bash
docker-compose run --rm --service-ports \
  -v $(pwd):/app \
  funding-bot \
  python main.py
```

---

## Production Deployment

### Docker Swarm

```bash
docker stack deploy -c docker-compose.yml funding
```

### Kubernetes

Create Deployment and Service manifests from `docker-compose.yml` configuration.

---

## Image Registry

Push to registry:

```bash
# Build
docker build -t funding-arbitrage-bot:latest .

# Tag
docker tag funding-arbitrage-bot:latest your-registry/funding-bot:v1.0.0

# Push
docker push your-registry/funding-bot:v1.0.0
```

---

## Version Control

Images are tagged with project version:

```bash
# Check version
cat VERSION

# Build with version tag
docker build -t funding-arbitrage-bot:$(cat VERSION) .
```

---

## Support

For issues:
1. Run pre-flight checks
2. Check container logs
3. Verify configuration files
4. Check resource limits

```bash
docker-compose run --rm funding-bot-check
docker-compose logs funding-bot
```
