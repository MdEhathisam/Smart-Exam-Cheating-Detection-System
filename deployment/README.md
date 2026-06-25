# SECD Production Deployment (Load-Balanced)

## What This Adds
- Two Flask backend instances (`backend_a`, `backend_b`)
- Nginx load balancer (`least_conn`) in front of backend instances
- MySQL service for persistent storage

## Prerequisites
- Docker Desktop with Compose
- Root `.env` populated with valid MySQL and JWT settings
- `DESKTOP_AGENT_SECRET` set in `.env` for signed desktop attestations

## Start
```bash
cd deployment
docker compose up --build
```

API will be available at `http://localhost:5000`.

## Notes
- This setup is production-leaning, but you should still add:
- HTTPS termination (TLS certificates)
- Centralized logging/metrics (ELK, Loki, Prometheus/Grafana)
- Managed secret storage (Vault, cloud secret manager)
- Database backup strategy and restore tests
