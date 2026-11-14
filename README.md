# LiteLLM: gateway do ecossistema B3

Ambiente de execução do [LiteLLM](https://docs.litellm.ai) para os projetos de inteligência financeira. A pasta guarda o que fica fora da imagem do Docker (configuração, `.env`, init do banco) e os scripts e notebooks que testam o gateway. Hoje ele roteia modelos, controla chaves e cotas, faz fallback entre provedores, cacheia respostas e manda os traces ao LangSmith. MCP e A2A passam por ele nas fases seguintes. Regra de domínio fica de fora. O desenho completo está em [`../ARQUITETURA.md`](../ARQUITETURA.md).

## O que sobe

| Serviço | Imagem | Para quê |
|---|---|---|
| `litellm` | `berriai/litellm` (oficial) | Proxy em `http://localhost:4000`, UI em `/ui` |
| `postgres` | `pgvector/pgvector:pg17` | Banco `litellm` (chaves, gastos) e banco `agentes` (reservado ao RAG e à memória) |
| `redis` | `redis:7-alpine` | Cache de inferência e estado do roteador |

Tudo escuta só em `127.0.0.1`. O Postgres e o Redis não têm porta publicada.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `docker-compose.yml` | Os três serviços, healthchecks e volumes |
| `config.yaml` | Auth, banco, cache, retry e fallback, callback do LangSmith, e os blocos de MCP e A2A (comentados) |
| `models.yaml` | Catálogo de modelos com aliases estáveis. Entra no `config.yaml` por `include` |
| `.env.example` | Modelo do `.env`, onde ficam todas as chaves |
| `postgres/init/` | SQL que roda só na primeira subida, com o banco `agentes` e a extensão `vector` |

## Como rodar

```bash
cp .env.example .env     # gere a master key, a salt key e as senhas (comandos no próprio arquivo)
# preencha GEMINI_API_KEY, ANTHROPIC_API_KEY e LANGSMITH_API_KEY
docker compose up -d
curl http://localhost:4000/health/liveliness
```

Depois de mexer no `config.yaml` ou no `models.yaml`: `docker compose restart litellm`.

## Aliases de modelo

Os agentes chamam o alias, nunca o nome do provedor.

| Alias | Modelo | Uso |
|---|---|---|
| `gemini-flash` | `gemini-3.5-flash-lite` | Agentes do dia a dia (padrão) |
| `gemini-pro` | `gemini-3.8-flash` | Consolidador, crítico, juiz dos evals |
| `claude-sonnet` | `claude-sonnet-5-5` | Segundo provedor e fallback |
| `embedding` | `gemini-embedding-001` | RAG da CVM e memória de longo prazo |

Fallback: `gemini-flash` e `gemini-pro` caem para `claude-sonnet`, e ele cai para `gemini-pro`. Só erros transitórios (429 e 5xx) disparam failover.

## Chamando o gateway

```bash
curl http://localhost:4000/v1/chat/completions \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" -H "Content-Type: application/json" \
  -d '{"model": "gemini-flash", "messages": [{"role": "user", "content": "Diga oi"}]}'
```

Os agentes não usam a master key. Crie uma chave virtual por agente, com orçamento e limites, na UI (`/ui`, aba Virtual Keys) ou por `POST /key/generate`, e use o alias no campo `model`.

## LangSmith

O callback `langsmith` já está ligado no `config.yaml`. Com `LANGSMITH_API_KEY` e `LANGSMITH_PROJECT` preenchidos no `.env`, cada chamada vira um run no projeto. Dois detalhes:

- `langsmith_batch_size: 1` envia cada log na hora, bom para desenvolver. Com volume, remova a linha e volte ao padrão do LiteLLM.
- A regra do pipeline de não usar `LANGSMITH_PROJECT` junto com `AGENT_ID` vale para o SDK do LangGraph. O callback do LiteLLM lê o `LANGSMITH_PROJECT` normalmente.

## Rede do ecossistema

Os projetos têm composes separados e conversam pela rede Docker `agentes-net`, que não pertence a nenhum deles. Crie uma vez, antes do primeiro `up` de qualquer projeto:

```bash
docker network create agentes-net
```

O LiteLLM entra nela e no `default`, onde ficam o Postgres e o Redis, que nenhum outro projeto enxerga. O MCP B3 entra só em `agentes-net`, com o apelido `mcp-b3`, então o gateway o chama em `http://mcp-b3:8000/mcp`. Um serviço novo (RAG, agente de carteira) entra do mesmo jeito: declara `agentes-net` como `external: true` e escolhe um apelido.

Por que não `host.docker.internal`: o MCP publica a porta só em `127.0.0.1`, e um container não alcança a porta do host que escuta só no loopback. Publicar em `0.0.0.0` resolveria, e deixaria um servidor sem login aberto para a rede local.

## MCP e A2A (Fase 5)

Os blocos `mcp_servers` e `agents` do `config.yaml` estão comentados, prontos para ligar. Antes de ligar o MCP B3, ele precisa do transporte HTTP/SSE e de um serviço na rede do Compose, porque hoje só fala stdio. O gateway de MCP responde em `http://localhost:4000/mcp/` e o de A2A em `http://localhost:4000/a2a/<agente>`, ambos com a chave virtual do chamador.

## Pendências e cuidados

- Fixe `LITELLM_IMAGE` numa versão estável no `.env` antes de sair do desenvolvimento. O padrão `main-stable` anda sozinho.
- Os IDs de Gemini do `models.yaml` vieram do pipeline. Os de Claude e do embedding eu não conferi no catálogo dos provedores; teste cada alias na primeira subida.
- `LITELLM_SALT_KEY` não pode mudar depois que há credenciais cadastradas pela UI.
- `docker compose down -v` apaga chaves virtuais e histórico de gastos.
