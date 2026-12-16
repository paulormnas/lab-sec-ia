# Atalhos do projeto. `make` sem alvo mostra a ajuda.
.PHONY: help ollama-up ollama-down ollama-status ollama-warm ollama-logs up down logs test test-caderno avaliar

help:
	@echo "make ollama-up      sobe o Ollama, baixa os modelos que faltam e os deixa carregados (stand by)"
	@echo "make ollama-status  servidor e modelos carregados"
	@echo "make ollama-warm    recarrega os modelos sem reiniciar o servidor"
	@echo "make ollama-down    descarrega os modelos e para o servidor"
	@echo "make up             ollama-up + docker compose up (API e Postgres)"
	@echo "make down           derruba a API e o Postgres (os dados ficam nos volumes)"
	@echo "make logs           logs da API"
	@echo "make test           testes do laboratório original (sem banco)"
	@echo "make test-caderno   testes do app (precisa de CADERNO_TEST_ADMIN_URL)"

ollama-up:
	@scripts/ollama.sh up
ollama-status:
	@scripts/ollama.sh status
ollama-warm:
	@scripts/ollama.sh warm
ollama-down:
	@scripts/ollama.sh down
ollama-logs:
	@scripts/ollama.sh logs

up: ollama-up
	docker compose up -d --build
	@echo "Caderno em http://127.0.0.1:8000"
down:
	docker compose down
logs:
	docker compose logs -f api

test:
	python -m pytest tests -q
test-caderno:
	python -m pytest tests_caderno -q
avaliar:
	python -m caderno.avaliacao --admin-url "$$CADERNO_TEST_ADMIN_URL" --saida docs/AVALIACAO_CADERNO.md
