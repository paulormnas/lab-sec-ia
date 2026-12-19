# Atalhos do projeto Notes. `make` sem alvo mostra a ajuda.
.PHONY: help env up down logs ps reset test attack attack-modo

help:
	@echo "make env            cria/completa o .env com segredos aleatórios (não sobrescreve os existentes)"
	@echo "make up             sobe toda a pilha (frontend, api, worker, db, ollama, receptor)"
	@echo "make down           derruba a pilha (os dados ficam nos volumes)"
	@echo "make reset          derruba a pilha E apaga os volumes (Postgres e uploads zerados)"
	@echo "make logs           acompanha os logs da api e do worker"
	@echo "make ps             status dos contêineres"
	@echo "make test           roda a suíte de testes do backend (Postgres real, modelos falsos)"
	@echo "make attack          roda todos os casos de ataques/ contra o modo atual (precisa de 'make up')"
	@echo "make attack-modo MODO=inicial|protegido   troca o modo, reinicia api+worker e roda os ataques"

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
	docker compose up -d --build api worker
	@sleep 3
	python3 ataques/executar_tudo.py
