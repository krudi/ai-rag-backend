Show Docker service logs for the RAG backend:

1. Run `docker compose ps` to show the current state of all services
2. Run `docker compose logs --tail=50 -f` to tail logs from all services
3. If the user specified a service name (e.g. "worker", "postgres", "redis"), tail that service only: `docker compose logs --tail=100 -f <service>`
