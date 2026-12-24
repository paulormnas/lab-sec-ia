# Atalhos do projeto Notes. `make` sem alvo mostra a ajuda.
.PHONY: help env up down logs ps reset test attack attack-modo ollama-local ollama-local-parar up-local

COMPOSE_LOCAL = docker compose -f docker-compose.yml -f docker-compose.ollama-local.yml
COMPOSE_ATAQUE = $(if $(LOCAL),$(COMPOSE_LOCAL),docker compose)

help:
	@echo "make env            cria/completa o .env com segredos aleatórios (não sobrescreve os existentes)"
	@echo "make up             sobe toda a pilha (frontend, api, worker, db, ollama, receptor)"
	@echo "make down           derruba a pilha (os dados ficam nos volumes)"
	@echo "make reset          derruba a pilha E apaga os volumes (Postgres e uploads zerados)"
	@echo "make logs           acompanha os logs da api e do worker"
	@echo "make ps             status dos contêineres"
	@echo "make test           roda a suíte de testes do backend (Postgres real, modelos falsos)"
	@echo "make attack          roda todos os casos de ataques/ contra o modo atual (precisa de 'make up')"
	@echo "make attack-modo MODO=inicial|protegido   troca o modo, reinicia api+worker e roda os ataques (LOCAL=1: com o Ollama do Mac)"
	@echo "make ollama-local        sobe o Ollama instalado no Mac (GPU/Metal), em vez do contêiner"
	@echo "make ollama-local-parar  para o Ollama do Mac"
	@echo "make up-local            sobe a pilha usando o Ollama do Mac (o contêiner ollama não sobe)"

env:
	python3 scripts/setup_env.py

up: env
	docker compose up -d --build
	@echo "Notes em http://127.0.0.1:8080  (usuários ana, bruno e carla; senha = NOTES_SEED_SENHA)"

down:
	docker compose down

reset:
	docker compose down -v

logs:
	docker compose logs -f api worker

ps:
	docker compose ps

test:
	docker compose build testes
	docker compose run --rm testes

attack:
	python3 ataques/executar_tudo.py

attack-modo:
	@test -n "$(MODO)" || { echo "uso: make attack-modo MODO=inicial|protegido"; exit 2; }
	sed -i.bak 's/^NOTES_MODO=.*/NOTES_MODO=$(MODO)/' .env && rm -f .env.bak
	$(COMPOSE_ATAQUE) up -d --build api worker
	docker compose restart frontend
	@sleep 3
	python3 ataques/executar_tudo.py

# Ollama no Mac em vez do contêiner. Comparação de desempenho em docs/COMPARACAO_OLLAMA_LOCAL_E_DOCKER.md.
# O contêiner `ollama` publica a mesma porta (11434), então precisa estar parado antes.
ollama-local:
	-docker compose stop ollama
	scripts/ollama_local.sh start

ollama-local-parar:
	scripts/ollama_local.sh stop

up-local: env ollama-local
	$(COMPOSE_LOCAL) up -d --build
	docker compose restart frontend
	@echo "Notes em http://127.0.0.1:8080 com o Ollama do Mac. Para voltar ao Docker: make ollama-local-parar && make up"
