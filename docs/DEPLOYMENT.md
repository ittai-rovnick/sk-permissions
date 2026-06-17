# Deployment Guide

## Local Development

### Prerequisites
- Python 3.11+
- Docker & Docker Compose
- PostgreSQL 15+ (or use Docker)
- Redis 7+ (or use Docker)

### Setup

```bash
# Clone and setup
git clone <repo>
cd sk-permissions

# Install dependencies
pip install -r requirements.txt

# Copy environment
cp .env.example .env
# Edit .env with your local URLs (or use defaults)

# Start services (PostgreSQL + Redis + API)
make docker-up

# Initialize database
python scripts/init_db.py

# Seed sample data (optional)
python scripts/seed_data.py

# Run server
python run.py
```

Server available at `http://localhost:8000`  
Swagger UI: `http://localhost:8000/docs`

## Production Deployment

### Environment Variables

Required in production:

```env
# Database (use managed PostgreSQL service)
DATABASE_URL=postgresql://user:pass@rds.amazonaws.com:5432/permission_db

# Cache (use managed Redis or ElastiCache)
REDIS_URL=redis://cache.amazonaws.com:6379

# Internal auth secret (generate long random string!)
INTERNAL_AUTH_SECRET=<generate-long-random-string>

# App config
DEBUG=false
HOST=0.0.0.0
PORT=8000
```

Generate a secure `INTERNAL_AUTH_SECRET`:
```bash
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

### Docker Image

Build:
```bash
docker build -t permission-service:1.0.0 .
```

Push to registry:
```bash
docker tag permission-service:1.0.0 <registry>/permission-service:1.0.0
docker push <registry>/permission-service:1.0.0
```

### Database Setup (Production)

1. Create PostgreSQL database (RDS, CloudSQL, etc.)
2. Run migrations:

```bash
export DATABASE_URL=postgresql://...
python scripts/init_db.py
```

Or manually via psql:
```bash
psql -h <host> -U <user> -d <dbname> -f migrations/001_initial_schema.sql
```

Ensure `uuid-ossp` and `ltree` extensions are available (they are on most managed PG services).

### Kubernetes Deployment

Example `deployment.yaml`:

```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: permission-service
spec:
  replicas: 3
  selector:
    matchLabels:
      app: permission-service
  template:
    metadata:
      labels:
        app: permission-service
    spec:
      containers:
      - name: api
        image: <registry>/permission-service:1.0.0
        ports:
        - containerPort: 8000
        env:
        - name: DATABASE_URL
          valueFrom:
            secretKeyRef:
              name: permission-secrets
              key: database-url
        - name: REDIS_URL
          valueFrom:
            secretKeyRef:
              name: permission-secrets
              key: redis-url
        - name: INTERNAL_AUTH_SECRET
          valueFrom:
            secretKeyRef:
              name: permission-secrets
              key: internal-auth-secret
        livenessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 10
          periodSeconds: 30
        readinessProbe:
          httpGet:
            path: /health
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 10
        resources:
          requests:
            cpu: 100m
            memory: 256Mi
          limits:
            cpu: 500m
            memory: 512Mi
---
apiVersion: v1
kind: Service
metadata:
  name: permission-service
spec:
  selector:
    app: permission-service
  ports:
  - port: 8000
    targetPort: 8000
  type: ClusterIP
```

Apply:
```bash
kubectl apply -f deployment.yaml
```

### Scaling & Load Balancing

The service is **stateless** → horizontally scalable. PostgreSQL and Redis are the only shared state.

- **Database**: Use connection pooling (e.g., PgBouncer)
- **Cache**: Use managed Redis with replication
- **API**: Run multiple replicas behind a load balancer

Example with AWS ALB:
```yaml
apiVersion: v1
kind: Service
metadata:
  name: permission-service-nlb
spec:
  type: LoadBalancer
  selector:
    app: permission-service
  ports:
  - port: 80
    targetPort: 8000
    protocol: TCP
```

### Monitoring

#### Health Check

```bash
curl -H "X-Internal-Auth: <secret>" http://localhost:8000/health
```

Returns:
```json
{
  "status": "ok",
  "dependencies": {
    "database": "healthy",
    "redis": "healthy"
  }
}
```

Any dependency unhealthy → status becomes "degraded".

#### Logging

Logs go to stdout. Capture with:
- Docker: `docker logs <container>`
- Kubernetes: `kubectl logs <pod>`
- CloudWatch/Stackdriver: Configure log forwarding in deployment

#### Metrics

The service emits logs with timestamps and levels. For Prometheus metrics, add a middleware (not yet implemented — can be added on demand).

### Maintenance

#### Database Backups

Backup your PostgreSQL database regularly:
```bash
pg_dump -h <host> -U <user> <dbname> | gzip > backup.sql.gz

# Restore:
gunzip < backup.sql.gz | psql -h <host> -U <user> <dbname>
```

#### Cache Recovery

Redis is ephemeral (used for caching only). If Redis goes down, the service works but slowly (all queries hit the database). No data loss.

#### Schema Upgrades

To modify the schema:
1. Create a new migration file in `migrations/`
2. Test on a replica/staging database
3. Apply in a maintenance window (brief cache flushes are safe)
4. Deploy updated code

### Entra Sync (Scheduled)

To sync users/teams from Entra on a schedule, run a cron job or use a task scheduler:

```bash
# Option 1: Kubernetes CronJob
apiVersion: batch/v1
kind: CronJob
metadata:
  name: entra-sync
spec:
  schedule: "0 * * * *"  # hourly
  jobTemplate:
    spec:
      template:
        spec:
          containers:
          - name: sync
            image: <registry>/permission-service:1.0.0
            command: ["python", "scripts/entra_sync.py"]
            env:
            - name: DATABASE_URL
              valueFrom:
                secretKeyRef:
                  name: permission-secrets
                  key: database-url
            - name: REDIS_URL
              valueFrom:
                secretKeyRef:
                  name: permission-secrets
                  key: redis-url
            # ... other env vars
          restartPolicy: OnFailure
```

Or use a task queue (Celery, etc.) for more control.

### Security Checklist

- [ ] `INTERNAL_AUTH_SECRET` is long (32+ chars) and rotated regularly
- [ ] Database has strong password, minimal privileges
- [ ] Redis has `requirepass` set in production
- [ ] All traffic to DB/Redis is encrypted (TLS/SSL)
- [ ] Network policies limit access to DB/Redis to the service only
- [ ] API is behind a reverse proxy (nginx, CloudFront, etc.) with HTTPS
- [ ] Logs don't contain sensitive data (no passwords, tokens in logs)
- [ ] Database backups are encrypted and stored securely
- [ ] Audit log is retained for compliance (e.g., 90 days)

### Rollback

To rollback to a previous version:

1. Keep the old container image tagged
2. Update deployment to reference old image
3. Kubernetes will roll back pods

No database migration is needed (the schema is backward-compatible).

### Troubleshooting Production

**Service won't start:**
```bash
docker logs <container>
# Check DATABASE_URL and REDIS_URL
# Check ltree extension: psql -c "CREATE EXTENSION IF NOT EXISTS ltree;"
```

**Slow permission checks:**
```bash
# Flush Redis cache (short-term fix)
redis-cli FLUSHDB
# Check database indexes: psql -c "\d resources"
# Check slow query log in PostgreSQL
```

**Database connection pooling issues:**
- Use PgBouncer or similar for connection pooling
- Set `PGBOUNCER_POOL_MODE=transaction`

## Support

For issues, check:
1. CLAUDE.md (development guide)
2. Logs (`docker logs` or `kubectl logs`)
3. Health endpoint (`/health`)
4. Database connectivity

---

**Last updated:** 2026-06-17
