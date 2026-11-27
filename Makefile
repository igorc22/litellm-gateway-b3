# Atalhos para subir o gateway e o MCP B3. O MCP tem compose próprio, em outra pasta, e este arquivo só o chama.
MCP_DIR := ../mcp-server-b3-finance

.PHONY: help rede up down restart logs ps health

help:
	@echo make up       - cria a rede, sobe o MCP B3 e o gateway
	@echo make down     - para os dois, sem apagar volumes
	@echo make restart  - reinicia o litellm depois de mexer no config.yaml ou no models.yaml
	@echo make logs     - acompanha os logs do litellm
	@echo make ps       - lista os containers dos dois projetos
	@echo make health   - testa o gateway e o MCP

# O traço na frente ignora o erro quando a rede já existe
rede:
	-docker network create agentes-net

# O MCP sobe antes porque o litellm o chama pela agentes-net
up: rede
	docker compose -f $(MCP_DIR)/docker-compose.yml up --build -d
	docker compose up -d

# Sem -v: o down -v apagaria chaves virtuais, gastos e servidores cadastrados na UI
down:
	docker compose down
	docker compose -f $(MCP_DIR)/docker-compose.yml down

restart:
	docker compose restart litellm

logs:
	docker compose logs -f litellm

ps:
	docker compose ps
	docker compose -f $(MCP_DIR)/docker-compose.yml ps

health:
	curl -s http://localhost:4000/health/liveliness
	curl -s http://localhost:8000/health
