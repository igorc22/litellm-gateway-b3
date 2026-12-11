# LiteLLM: gateway do ecossistema B3

Ambiente de execução do [LiteLLM](https://docs.litellm.ai) para os projetos de inteligência financeira. A pasta guarda o que fica fora da imagem do Docker (configuração, `.env`, init do banco e o bootstrap das chaves). Ele roteia modelos, controla chaves e cotas, faz fallback entre provedores, cacheia respostas e manda os traces ao LangSmith. O MCP B3 e o agente do pipeline (A2A) já estão cadastrados nele. Regra de domínio fica de fora.

## Desenho

![Arquitetura do gateway: clientes chamam o LiteLLM, que usa Postgres e Redis no compose próprio, fala com o MCP Financeiro e com o agente Pipeline B3 pela rede agentes-net e roteia modelos e traces para Gemini, Claude e LangSmith](docs/img/litellm-arquitetura.png)

Os clientes chamam um endpoint só, e o proxy decide para onde cada pedido vai. O Redis fica na rede privada do compose. O Postgres também está nela e entra ainda na `agentes-net`, com o apelido `postgres-agentes`, para a memória da carteira. O MCP Financeiro e o agente Pipeline B3 têm compose próprio e chegam ao gateway pela rede `agentes-net`. O verde marca o que já está no código e o cinza o que ainda não existe.

## O que sobe

| Serviço | Imagem | Para quê |
|---|---|---|
| `litellm` | `berriai/litellm` (oficial) | Proxy em `http://localhost:4000`, UI em `/ui` |
| `postgres` | `pgvector/pgvector:pg17` | Banco `litellm` (chaves, gastos) e banco `agentes` (reservado ao RAG e à memória) |
| `redis` | `redis:7-alpine` | Cache de inferência e estado do roteador |

Tudo o que tem porta publicada escuta só em `127.0.0.1`. O Postgres e o Redis não têm porta publicada: o `litellm` os alcança pelo nome (`postgres:5432` e `redis:6379`) na rede `default` do compose, então a porta no host não serviria para o gateway e só abriria mais uma entrada para o banco, que guarda chaves virtuais e gastos, e para o cache. O Redis fica fora da `agentes-net`. O Postgres entra nela com o apelido `postgres-agentes`, e o único papel criado para quem vem de fora é o `carteira_memoria`, que só abre o banco `agentes` (ver `postgres/migracoes/`). A consequência é que nada no host conecta neles direto. Para olhar por dentro, entre pelo container:

```bash
docker compose exec postgres psql -U litellm -d litellm
docker compose exec redis sh -c 'redis-cli -a "$REDIS_PASSWORD"'
```

Se um dia você precisar de um cliente gráfico, publique a porta com `127.0.0.1:5432:5432` no serviço `postgres`, nunca só `5432:5432`, que abriria o banco para a rede local.

## Arquivos

| Arquivo | O que faz |
|---|---|
| `docker-compose.yml` | Os três serviços, healthchecks e volumes |
| `config.yaml` | Auth, banco, cache, retry e fallback, callback do LangSmith |
| `models.yaml` | Catálogo de modelos com aliases estáveis. Entra no `config.yaml` por `include` |
| `guardrails.yaml` | O juiz de recomendação (`llm_as_a_judge`, só registrando), pedido no corpo da chamada. Entra no `config.yaml` por `include` |
| `.env.example` | Modelo do `.env`, onde ficam todas as chaves |
| `postgres/init/` | SQL que roda só na primeira subida, com o banco `agentes` e a extensão `vector` |
| `postgres/migracoes/` | SQL rodado à mão com o volume já existente: o papel e o schema da memória da carteira |
| `servidores.yaml` | O servidor MCP `b3_finance` e os agentes A2A, no formato que o `config.yaml` aceita |
| `bootstrap/` | O inventário do que o gateway precisa, a descrição das chaves (`gateway.yaml`), o script que cria time e chaves pela API e o teste num gateway isolado |
| `Makefile` | Atalhos para subir o gateway junto com o MCP B3 (`make help` lista) |

## Como rodar

```bash
cp .env.example .env     # gere a master key, a salt key e as senhas (comandos no próprio arquivo)
# preencha GEMINI_API_KEY, ANTHROPIC_API_KEY e LANGSMITH_API_KEY
docker compose up -d
curl http://localhost:4000/health/liveliness
```

Depois de mexer no `config.yaml`, no `models.yaml` ou no `guardrails.yaml`: `docker compose restart litellm`.

## Subir do zero

Para quem clona o ecossistema. Os cadastros que antes eram feitos pela UI estão em arquivo e em script, e o inventário de cada item, com a origem, está em `bootstrap/inventario.md`.

Enquanto o gateway em uso não migra para o arquivo (pendência abaixo), o `config.yaml` não inclui o `servidores.yaml`. Num ambiente novo, acrescente `- servidores.yaml` à lista `include` do `config.yaml` e monte o arquivo no serviço `litellm` do `docker-compose.yml` (`./servidores.yaml:/app/servidores.yaml:ro`, ao lado do `guardrails.yaml`) antes do `up`; sem isso, o bootstrap para com "não achei b3_finance".

```bash
docker network create agentes-net                     # uma vez
cp .env.example .env                                  # e preencha
docker compose up -d
docker compose exec -T postgres psql -U litellm -d postgres   -v senha="$(grep '^CARTEIRA_MEMORIA_PASSWORD=' .env | cut -d= -f2-)" < postgres/migracoes/02-carteira-memoria.sql
uv run bootstrap/bootstrap.py --simular               # mostra o que vai criar
uv run bootstrap/bootstrap.py                         # cria o time e as chaves
uv run bootstrap/conferir.py                          # confere servidor MCP e agentes
```

O bootstrap cria cada chave com o valor que já está no `.env` do projeto dono, então ele precisa dos projetos lado a lado na mesma pasta e com o `.env` preenchido:

| Projeto | Variável no próprio `.env` | Chave que o bootstrap cria |
| :--- | :--- | :--- |
| `pipeline-inteligencia-financeira-b3-mcp` | `LITELLM_API_KEY` (um valor `sk-` escolhido por você) | `pipeline_inteligencia_b3` |
| `pipeline-analise-carteira-investimentos` | `LITELLM_API_KEY` (idem) e `CARTEIRA_MEMORIA_URL` | `carteira_b3` |

O script pode rodar de novo: ele procura o time e as chaves pelo alias e só muda o que difere, sem imprimir chave. `bash bootstrap/teste/rodar.sh` sobe um gateway à parte, na porta 4100 e com volume próprio, roda a migração e o bootstrap duas vezes, confere e derruba tudo.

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

O LiteLLM entra nela e no `default`, onde ficam o Postgres e o Redis. O Redis só existe no `default`; o Postgres também entra na `agentes-net`, com o apelido `postgres-agentes`, para a memória da carteira. O MCP B3 entra só em `agentes-net`, com o apelido `mcp-b3`, então o gateway o chama em `http://mcp-b3:8000/mcp`. Um serviço novo (RAG, agente de carteira) entra do mesmo jeito: declara `agentes-net` como `external: true` e escolhe um apelido.

Por que não `host.docker.internal`: o MCP publica a porta só em `127.0.0.1`, e um container não alcança a porta do host que escuta só no loopback. Publicar em `0.0.0.0` resolveria, e deixaria um servidor sem login aberto para a rede local.

## MCP e A2A

Servidores MCP e agentes A2A foram cadastrados pela UI e ficam no Postgres. A mesma configuração está agora em `servidores.yaml`; o gateway em uso passa a lê-la quando o `config.yaml` incluir esse arquivo e os cadastros da UI saírem do banco, porque um cadastro no banco com o mesmo nome vence o do arquivo. O teste do bootstrap já sobe com ele. O gateway de MCP responde em `http://localhost:4000/mcp/` e o de A2A em `http://localhost:4000/a2a/<agente>`, ambos com a chave virtual do chamador.

![Aba Agents da UI do LiteLLM com o agente pipeline-b3 cadastrado e o status Needs Setup](docs/img/litellm-ui-agents.png)

O `pipeline-b3` está cadastrado na aba Agents, apontando para `http://pipeline-b3:10001` pela rede `agentes-net`. O status `Needs Setup` não diz respeito ao servidor: a UI o mostra enquanto o agente não tem chave virtual associada nem JWT configurado. A captura é anterior ao `pipeline-b3-mcp`, também cadastrado, que lê modelo e dados só pelo gateway e é o destino da carteira.

## Pendências e cuidados

- Fixe `LITELLM_IMAGE` numa versão estável no `.env` antes de sair do desenvolvimento. O padrão `main-stable` anda sozinho.
- Os IDs de Gemini do `models.yaml` vieram do pipeline. O alias `embedding` (`gemini-embedding-001`) responde desde o estudo de memória da carteira, que o usa com 1536 dimensões. Os de Claude eu não conferi no catálogo do provedor; teste o alias na primeira subida.
- `LITELLM_SALT_KEY` não pode mudar depois que há credenciais cadastradas pela UI.
- `docker compose down -v` apaga chaves virtuais e histórico de gastos.
