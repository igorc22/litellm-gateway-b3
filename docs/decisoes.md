# O MCP B3 chega aos agentes pelo gateway: as decisões por trás do LiteLLM

Este arquivo registra o que o gateway já faz e por que ficou assim. Em 15 de novembro de 2026 cadastramos o `mcp-server-b3-finance` no LiteLLM e fizemos os primeiros testes de ponta a ponta. A configuração dos modelos ainda não passou por teste real; está na seção sobre o que falta.

## O gateway ficou fora do caminho do MCP até ele ter um segundo consumidor

O `ARQUITETURA.md` manda o MCP nascer standalone e só passar por trás do gateway quando um segundo consumidor justificar a segregação de ferramentas por chave. Ligamos os dois agora por um motivo mais modesto: praticar o LiteLLM com uma peça real, que já responde. Isso não muda a regra. O pipeline continua falando direto com o MCP, e o bypass por flag segue valendo para todo cliente.

## Uma rede própria do ecossistema

Os projetos têm composes separados, e o container do LiteLLM precisava chegar no do MCP. A primeira ideia foi `host.docker.internal:8000`. Ela não funciona enquanto o MCP publicar a porta só em `127.0.0.1`, que é o que ele faz de propósito: o servidor não tem login e cada chamada gasta cota das APIs. Um container não alcança uma porta que o host escuta só no loopback, e o erro que aparece no cadastro é de conexão, sem nenhuma pista sobre rede.

Em vez de abrir a porta para a rede local, criamos a rede Docker `agentes-net`, que não pertence a nenhum projeto e é declarada como `external: true` nos dois composes. O MCP entra só nela, com o apelido `mcp-b3`, e o gateway entra nela e no `default`. O Postgres e o Redis ficam no `default`, então nenhum outro projeto enxerga o banco. A URL que o gateway usa é `http://mcp-b3:8000/mcp`. O apelido sobrevive a uma troca de nome do serviço, e um RAG ou um agente de carteira entram do mesmo jeito, com um apelido próprio.

## O cadastro foi feito pela UI, e isso decide onde ele mora

O servidor `b3_finance` foi criado pela interface do LiteLLM, com transporte `http` e autenticação `none`. Pela UI e pela API, o cadastro vai para o Postgres. Depois de um `docker compose restart litellm` o servidor continuou listado, e o banco `litellm` tem uma linha em `"LiteLLM_MCPServerTable"` com alias, URL, transporte e autenticação.

O que está escrito no `config.yaml` (os blocos `mcp_servers` e `agents`, hoje comentados) fica no arquivo e não entra no banco. Os dois caminhos convivem, mas quem edita pela UI não vê o que veio do arquivo, e o contrário também vale. Por enquanto a UI é a fonte, porque o objetivo é aprender. Quando o cadastro precisar de revisão em pull request, o arquivo passa a ser a fonte. Um `docker compose down -v` apaga o volume do Postgres e leva o cadastro junto.

## O que os testes mostraram

Pela API, o servidor aparece com o alias `b3_finance`. Em `http://localhost:4000/mcp/`, com a master key no cabeçalho `x-litellm-api-key`, o gateway lista 9 tools, todas com o prefixo do servidor: `b3_finance-get_stock_quote`, `b3_finance-get_risk_metrics` e as outras sete. A chamada a `b3_finance-get_economic_indicators` para a SELIC voltou sem erro, com 13,75% a.a. e a data de referência de 15/11/2026, vinda do Banco Central.

O prefixo tem consequência: um cliente que passar a falar com o gateway chama `b3_finance-get_stock_quote`, e não `get_stock_quote`. O pipeline precisa dessa troca de nome no dia em que migrar, e o `LITELLM_ENABLED=false` tem de devolver o nome original.

## O que ainda falta

- Os aliases de modelo (`gemini-flash`, `gemini-pro`, `claude-sonnet`, `embedding`) não receberam nenhuma chamada. As três chaves (`GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `LANGSMITH_API_KEY`) estão vazias no `.env`. Os IDs de Claude e do embedding não foram conferidos no catálogo dos provedores.
- O callback do LangSmith está ligado e sem teste: nenhum trace foi enviado.
- O fallback entre provedores está configurado e nunca foi disparado.
- Tudo foi chamado com a master key. Falta uma chave virtual por agente, com orçamento e a lista de tools que ela pode usar, que é o que a arquitetura espera do gateway.
- O MCP segue sem autenticação. Dentro da `agentes-net` qualquer container que entre na rede o alcança, e o gateway não protege essa rota.
- A tool `search_financial_news` e as de cotação dependem das chaves da Brapi e da Tavily no `.env` do MCP. Só a de indicadores do Banco Central foi chamada.
