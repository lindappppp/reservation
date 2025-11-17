# Useful Docker commands
docker exec -it backend-db-1 bash
docker exec -it backend-backend-1 bash
docker ps --format "table {{.Names}}\t{{.Image}}\t{{.Status}}"
docker compose logs -f backend
docker compose up --force-recreate --build
docker compose -p backend-test -f docker-compose.test.yaml up --build  --force-recreate