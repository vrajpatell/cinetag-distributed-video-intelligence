# Self-host CineTag

This deployment runs the production API and worker on a single persistent Linux host. The public website can stay on Vercel. Use a host with Docker Engine, Docker Compose v2.39 or later, persistent disk for media and models, and memory sized for the selected Ollama models. Allow inbound TCP 80 and 443. Point two DNS records at the host for the API and signed media URLs. Model downloads need outbound internet access on initial startup.

| Former GCP dependency | Self-hosted implementation |
| --- | --- |
| Cloud Run API, worker, migration job | Compose services running FastAPI, Celery, and Alembic |
| Cloud SQL | PostgreSQL with pgvector on a persistent volume |
| Cloud Storage and IAM signing | Private SeaweedFS bucket with scoped, expiring S3 signatures |
| Pub/Sub and Memorystore | Celery tasks on Valkey with authentication and append-only persistence |
| Secret Manager and service accounts | Host-managed Compose secrets, application role keys and S3 credentials |
| Cloud Build, Artifact Registry and deployment identity | BuildKit builds the local image from the checked-out Git commit |
| HTTPS ingress and media delivery | Caddy handles TLS and forwards signed media range requests to SeaweedFS |
| Cloud Logging and Monitoring | Container logs with rotation and a private Prometheus scraper and 5xx and scrape-failure alerts |

The media endpoint serves the original data directly. This installation uses one host and one copy of each named volume. Multi-host failover, geographically distributed edge caching, off-host backups and paging require separate infrastructure. Reusing the legacy GCP workflow is optional.

## Start a new installation

Run these commands from the repository root on the target host. Substitute hostnames you control. Keep the generated configuration private and back it up with the database and object store.

```sh
python3 infra/selfhost/init-env.py \
  --api-domain api.example.com \
  --media-domain media.example.com \
  --web-origin https://cinetag-distributed-video-intellige.vercel.app

docker compose --env-file .env.selfhost -f compose.selfhost.yaml config --quiet
docker compose --env-file .env.selfhost -f compose.selfhost.yaml up -d --build
docker compose --env-file .env.selfhost -f compose.selfhost.yaml ps -a
```

The first boot creates the database, applies migrations, and downloads the text, vision and embedding models. The worker waits for model initialization. Faster-whisper downloads its transcription model on first use and caches it on the worker volume. The production configuration uses strict providers. Check model and worker logs if processing fails. The embedding model produces vectors shorter than the existing indexed column. Automatic search uses the JSON vector path for those embeddings.

## Verify and connect the website

1. Request `https://api.example.com/ready` and check for HTTP 200. An anonymous request to `/api/videos` should receive 401.
2. From a trusted client, use the configured admin or service key in the `X-API-Key` header to initialize an upload, PUT the video at the returned URL with its required headers, and complete it. Signed PUTs expire after 15 minutes. The client must preserve the hostname and query string. Check worker logs and job status, then request the playback URL and test a byte range.
3. Set Vercel's `NEXT_PUBLIC_API_BASE_URL` to the verified HTTPS API origin and redeploy the frontend. The public client can check health. Private data and mutations still require an authenticated client. Never place an operator key in a public frontend variable.
4. Use `docker compose --env-file .env.selfhost -f compose.selfhost.yaml logs api worker` to inspect processing. Prometheus scrapes `/metrics` using a dedicated key that cannot read videos or submit jobs.

## Existing GCP installations

Schedule a maintenance window and quiesce writes and workers before moving live data. Restore the PostgreSQL dump into the new database and copy every GCS object into the SeaweedFS bucket with the same object key. Preserve IDs in the database. Compare object counts, sizes and sampled checksums, then test a known video through playback, transcript, catalog and search before switching the frontend. Pub/Sub backlog is separate from PostgreSQL. Drain it or reconcile unfinished processing jobs before allowing new submissions. Retain the old installation until the restored data and application have been verified. This deployment does not copy or delete cloud resources.

For upgrades, back up PostgreSQL and SeaweedFS, check out the desired revision, rerun the same Compose command and verify readiness and playback. Keep the named volumes and the original secrets. Restore backups into a separate installation to validate recovery.
