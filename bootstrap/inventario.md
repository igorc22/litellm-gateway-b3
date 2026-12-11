# Inventário do gateway

Tudo o que os projetos do ecossistema precisam do gateway para funcionar, com a origem de cada item. Levantado em 2026-12-10, lendo a API de administração do gateway (LiteLLM 1.109.1) com a master key e os README, `.env.example` e diários dos projetos vizinhos. Nenhuma chave aparece aqui: as chaves virtuais estão pelo alias. Mais tarde, no mesmo dia, as linhas do servidor, dos agentes, do guardrail e das variáveis foram atualizadas para o que o bootstrap e o juiz deixaram em arquivo.

Origem: **arquivo** (já sobe com o `config.yaml`, o `models.yaml` ou o `.env`), **interface** (cadastrado pela UI e guardado só no Postgres) ou **API** (criado por chamada de administração e guardado só no Postgres). Destino é para onde o item vai no bootstrap.

## Modelos e roteamento

| Item | O que é | Quem usa | Origem | Destino |
| :--- | :--- | :--- | :--- | :--- |
| `gemini-flash`, `gemini-pro`, `claude-sonnet`, `embedding` | aliases de modelo (`db_model` falso na listagem) | os três projetos | arquivo (`models.yaml`) | continua no arquivo |
| fallbacks, retry, cache Redis, callback do LangSmith | roteamento e observabilidade | todos | arquivo (`config.yaml`) | continua no arquivo |
| `user_url_allowed_hosts: ["pipeline-b3", "pipeline-b3-mcp"]` | hosts internos aceitos no cadastro de agente | agentes A2A | arquivo (`config.yaml`) | continua no arquivo |

## Servidor MCP

| Item | O que é | Quem usa | Origem | Destino |
| :--- | :--- | :--- | :--- | :--- |
| `b3_finance` | servidor `http://mcp-b3:8000/mcp`, transporte HTTP, sem autenticação, `allow_all_keys` falso | `pipeline-b3-mcp` e a carteira | interface | arquivo (`servidores.yaml`) |
| `allowed_tools` do `b3_finance` | as 12 tools: `get_stock_quote`, `get_fundamental_data`, `get_historical_prices`, `get_quarterly_history`, `get_piotroski_score`, `detect_stock_anomalies`, `get_economic_indicators`, `search_financial_news`, `get_risk_metrics`, `search_web`, `get_company_profile`, `get_cdi_history` | todos os clientes MCP | interface e API (a 12ª entrou por `PUT /v1/mcp/server`) | junto do servidor |

## Agentes A2A

| Item | O que é | Quem usa | Origem | Destino |
| :--- | :--- | :--- | :--- | :--- |
| `pipeline-b3-mcp` | cartão com a URL `http://pipeline-b3-mcp:10001`, skill `analisar_acao`; permissão própria de usar todas as tools do `b3_finance` | a carteira | interface | arquivo (`servidores.yaml`) |
| `pipeline-b3` | cartão com a URL `http://pipeline-b3:10001`, skill `analisar_acao`, sem permissão de MCP | ninguém hoje (é o pipeline original, que chama o provedor direto) | interface | arquivo (`servidores.yaml`), mantido para o pipeline original |

## Time e chaves virtuais

| Item | O que é | Quem usa | Origem | Destino |
| :--- | :--- | :--- | :--- | :--- |
| time `projeto_pessoal` | time das duas chaves, com `all-proxy-models`, todos os servidores MCP (`all-proxy-mcpservers`) e sem orçamento; sem a permissão de MCP do time, a chave não pode pedir servidor | as chaves | interface | script |
| chave `carteira_b3` | conta de serviço no time; modelos `gemini-flash`, `gemini-pro`, `claude-sonnet` e `embedding`; tools `get_stock_quote`, `get_historical_prices`, `get_company_profile`, `get_cdi_history` e `get_fundamental_data`; agente `pipeline-b3-mcp`; limite de US$ 2,00 sem renovação | `LITELLM_API_KEY` da carteira | interface e API (`/key/update` em 2026-12-08 a 2026-12-10) | script, com o valor do `.env` da carteira |
| chave `pipeline_inteligencia_b3` | conta de serviço no time; modelos `gemini-flash` e `gemini-pro`; todas as tools do `b3_finance` (`*`); limite de US$ 5,00 sem renovação | `LITELLM_API_KEY` do `pipeline-inteligencia-financeira-b3-mcp` | interface e API | script, com o valor do `.env` daquele projeto |

## Guardrail

| Item | O que é | Quem usa | Origem | Destino |
| :--- | :--- | :--- | :--- | :--- |
| juiz de recomendação | `llm_as_a_judge` em `logging_only`, pedido pela carteira no corpo de cada chamada, porque guardrail por chave exige LiteLLM Enterprise | a carteira | arquivo (`guardrails.yaml`) | continua no arquivo |

## Postgres

| Item | O que é | Quem usa | Origem | Destino |
| :--- | :--- | :--- | :--- | :--- |
| banco `agentes` com a extensão `vector` | reservado ao RAG e à memória | a carteira | arquivo (`postgres/init/`, só com volume vazio) | continua no arquivo |
| papel `carteira_memoria`, schema `carteira` | memória da carteira | a carteira | arquivo, rodado à mão (`postgres/migracoes/02-carteira-memoria.sql`) | entra na sequência do bootstrap |
| Postgres na `agentes-net` com o apelido `postgres-agentes` | acesso da carteira ao banco | a carteira | arquivo (`docker-compose.yml`) | continua no arquivo |

## Variáveis de ambiente por projeto

| Projeto | Variáveis no `.env.example` | Lacuna |
| :--- | :--- | :--- |
| `litellm` | `LITELLM_MASTER_KEY`, `LITELLM_SALT_KEY`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `REDIS_PASSWORD`, `CARTEIRA_MEMORIA_PASSWORD`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `LANGSMITH_API_KEY`, `LANGSMITH_PROJECT`, `LANGSMITH_DEFAULT_RUN_NAME`, `LANGSMITH_TENANT_ID`, `LITELLM_LOG` | nenhuma |
| `pipeline-inteligencia-financeira-b3-mcp` | `LITELLM_BASE_URL`, `LITELLM_API_KEY`, `LLM_ALIAS`, `LLM_METODO_SAIDA`, `MCP_PREFIXO`, `MCP_TIMEOUT`, `LOG_LEVEL`; opcionais `SANITIZACAO_ATIVA`, `SANITIZACAO_MODELO`, `EVAL_MODELO`, `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_AGENT_ID` e `LANGSMITH_AGENT_ENVIRONMENT` | nenhuma: o README manda registrar pelo bootstrap deste repositório |
| `pipeline-analise-carteira-investimentos` | `LITELLM_BASE_URL`, `LITELLM_API_KEY`; opcionais `LANGSMITH_TRACING`, `LANGSMITH_API_KEY`, `LANGSMITH_WORKSPACE_ID`, `LANGSMITH_PROJECT`, `LANGSMITH_HIDE_INPUTS`, `LANGSMITH_HIDE_OUTPUTS` e `CARTEIRA_MEMORIA_URL` | nenhuma |
| `mcp-server-b3-finance` | `BRAPI_TOKEN`, `TAVILY_API_KEY`, `NEWS_API_KEY`, `LOG_LEVEL` | nenhuma: o MCP não fala com o gateway |
| `pipeline-inteligencia-financeira-b3` | `GEMINI_API_KEY`, `BRAPI_API_KEY`, `TAVILY_API_KEY`, `NEWS_API_KEY`, `LOG_LEVEL`, `DEEPEVAL_TELEMETRY_OPT_OUT` | nenhuma: o pipeline original não passa pelo gateway |

## O que o `config.yaml` aceita (G5)

Conferido em 2026-12-10 no código do LiteLLM 1.109.1 do container (`proxy_server.py`, `agent_registry.py`, `mcp_server_manager.py` e `key_management_endpoints.py`):

- `mcp_servers`: aceita `alias`, `url`, `transport`, `auth_type`, `description` e um `server_id` fixo. Não aceita a lista `allowed_tools` do servidor. A restrição de tools continua valendo pela permissão de cada chave (`mcp_tool_permissions`), que é o que de fato separa o que cada cliente enxerga.
- `agents` (ou `agent_list`): aceita `agent_name` e `agent_card_params` (o cartão, com a URL). O id de um agente do arquivo é derivado do nome e do cartão, e um cadastro no banco com o mesmo nome vence o do arquivo. Para o arquivo valer, o cadastro antigo da interface tem de sair, e a permissão de agente das chaves tem de apontar para o id novo.
- `guardrails`: aceita a definição do guardrail. A ligação a uma chave não fica no arquivo: é o campo `guardrails` da chave, gravado nos metadados dela pela API, e sem licença Enterprise a API responde 403. Por isso a carteira pede o juiz no corpo da chamada.

Daí a divisão:

| Vai para o arquivo | Vai para o script |
| :--- | :--- |
| o servidor `b3_finance` com o `server_id` de hoje, para as permissões das chaves continuarem apontando para ele | o time `projeto_pessoal` |
| os agentes `pipeline-b3-mcp` e `pipeline-b3`, com o cartão | as duas chaves, com o valor do `.env` de cada projeto, modelos, orçamento e as tools do `b3_finance` |
| a definição do guardrail (`guardrails.yaml`) | a permissão de agente de cada chave, resolvida pelo nome do agente no momento do bootstrap |
| | a ligação do guardrail a uma chave: o script aceita o campo, mas o `gateway.yaml` não o preenche, porque exige Enterprise |
| | a permissão própria do agente `pipeline-b3-mcp` sobre as tools do `b3_finance`, se o arquivo não a aceitar |

A migração do Postgres continua como script SQL rodado à mão, antes do bootstrap.

## Ordem para subir do zero

1. `docker network create agentes-net`.
2. `litellm`: `.env` a partir do `.env.example`, `docker compose up -d`, migração do Postgres.
3. `mcp-server-b3-finance` e `pipeline-inteligencia-financeira-b3-mcp` de pé na `agentes-net`, porque o cadastro do servidor e do agente aponta para eles.
4. Bootstrap do gateway (G5): servidor MCP, agentes, time e chaves.
5. Carteira: `.env` com a chave criada e a `CARTEIRA_MEMORIA_URL`.
