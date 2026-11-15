# Um gateway na frente de tudo: as decisões por trás do LiteLLM do ecossistema

Montei este ambiente para ter um ponto único entre os agentes e o que eles consomem: modelos de linguagem, servidores MCP e, mais adiante, outros agentes por A2A. Eu também queria aprender a operar o LiteLLM de verdade, com uma peça real do ecossistema atrás dele em vez de um exemplo de documentação. A primeira peça foi o servidor MCP da B3.

## Só configuração, sem imagem própria

Antes de escrever qualquer arquivo comparei três formas de montar a pasta:

- Compose completo com a imagem oficial do LiteLLM, o Postgres e o Redis, tudo configurado por arquivos montados.
- Só o LiteLLM, apontando para um Postgres e um Redis externos que eu montaria depois.
- Um Dockerfile próprio sobre a imagem do LiteLLM, para o proxy subir o MCP por stdio dentro do próprio container.

Fiquei com a primeira. A segunda deixaria o gateway sem painel de chaves virtuais e sem cache até a infraestrutura existir, e nada externo existia ainda. A terceira prendia o MCP ao ciclo de vida do proxy, quando cada componente precisa subir, cair e ser atualizado sozinho.

Com isso, o que muda fica em três lugares. O `config.yaml` guarda autenticação, banco, cache, retry, fallback e o callback do LangSmith. O `models.yaml` guarda o catálogo de modelos e entra no config por `include`, o que me deixa mexer nos modelos sem reler o resto. O `.env` guarda todos os segredos, e os YAMLs só leem variáveis de ambiente. O Postgres sobe com pgvector e com um segundo banco já criado, porque o RAG e a memória de longo prazo vão precisar dele, e o Redis cuida do cache de inferência e do estado do roteador.

## Aliases no lugar do nome do provedor

Os agentes chamam `gemini-flash`, `gemini-pro`, `claude-sonnet` e `embedding`, e o nome real do modelo aparece só no `models.yaml`. Trocar de provedor passa a ser editar uma linha do catálogo, sem tocar em nenhum cliente. O custo é a disciplina de tratar o alias como contrato: renomear um quebra todo agente que o usa.

O retry ficou com o gateway, e só para erro que passa sozinho: limite de taxa e falha 5xx do provedor. Os clientes usam `max_retries` igual a zero, porque tentativa empilhada em duas camadas multiplica a quantidade de chamadas justamente quando o provedor está ruim. Erro de autenticação e requisição inválida não repetem em lugar nenhum, já que repetir não muda o resultado. O fallback segue a mesma lógica: o Gemini cai para o Claude, e o Claude cai para o Gemini mais forte.

## O gateway na frente do MCP, sem obrigar ninguém

O servidor MCP nasceu para ser usado direto pelo cliente, e eu quis manter isso. Passar tudo pelo gateway só faz sentido quando existir mais de um consumidor e eu quiser dar a cada chave acesso a um conjunto diferente de tools. Mesmo assim liguei os dois agora, por uma razão mais simples: era a melhor forma de praticar o LiteLLM com algo que já funcionava e que eu conhecia por dentro.

Nada disso muda o caminho dos agentes. O pipeline continua falando direto com o MCP, e todo cliente mantém a flag que desliga o gateway e chama o provedor ou o MCP sem intermediário. Se o proxy cair, a análise não pode cair junto.

## Uma rede só do ecossistema

Cada projeto tem o próprio compose, então o container do LiteLLM precisava de um caminho até o do MCP. A primeira ideia foi `host.docker.internal`. Ela falha enquanto o MCP publicar a porta apenas em `127.0.0.1`, e ele publica assim de propósito: o servidor não tem login e cada chamada gasta cota das APIs. Um container não alcança uma porta que o host escuta só no loopback, e o erro que aparece no cadastro é de conexão, sem nenhuma pista sobre a rede. Abrir a porta para a rede local resolveria e deixaria um servidor sem autenticação exposto, então descartei.

No lugar disso criei uma rede Docker própria, `agentes-net`, que não pertence a nenhum projeto e é declarada como externa nos dois composes. O MCP entra só nela, com o apelido `mcp-b3`. O gateway entra nela e na rede privada do compose, onde ficam o Postgres e o Redis, que assim continuam invisíveis para os outros serviços. O gateway chama o MCP em `http://mcp-b3:8000/mcp`, e o apelido sobrevive a uma troca de nome do serviço. Um RAG ou um agente de carteira entram do mesmo jeito, cada um com o seu apelido.

## O cadastro mora no banco

Cadastrei o servidor pela interface do LiteLLM, com transporte HTTP e sem autenticação. Esse caminho grava no Postgres, e confirmei reiniciando o gateway: o servidor continuou lá, e a linha estava na tabela de servidores MCP do banco do LiteLLM.

O que eu escrever no `config.yaml` não vai para o banco, e quem edita pela interface não enxerga o que veio do arquivo. Os dois caminhos convivem, mas eu preciso escolher uma fonte para cada coisa. Por enquanto a interface é a fonte, porque estou aprendendo e quero ver o efeito de cada campo na hora. Quando o cadastro precisar de revisão em pull request, passo a fonte para o arquivo. Um `down -v` apaga o volume do Postgres e leva o cadastro junto, algo que preciso lembrar ao mexer no ambiente.

## O prefixo que o gateway põe nas tools

Ao listar as tools pelo gateway, cada nome vem com o alias do servidor na frente: `b3_finance-get_stock_quote`, e não `get_stock_quote`. A chamada que fiz pelo gateway, com uma tool de indicadores do Banco Central que não exige chave, voltou sem erro, então o caminho completo funciona.

O prefixo tem uma consequência para a migração. Quando o pipeline passar a usar o gateway, o nome da tool muda no cliente, e a flag que desliga o gateway precisa devolver o nome original. Os prompts e os testes que citam o nome da tool entram na mesma conta.

## O que ainda não resolvi

Os aliases de modelo estão configurados e nenhum recebeu uma chamada real, porque as chaves de Gemini, Claude e LangSmith ainda estão vazias no `.env`. Também não conferi os identificadores de Claude e do embedding no catálogo dos provedores. O callback do LangSmith está ligado sem nenhum trace enviado, e o fallback entre provedores nunca foi disparado, então os dois são hoje apenas configuração.

Fora os modelos, ficam estas pendências:

- Tudo o que chamei até aqui usou a chave de administrador. Falta uma chave virtual por agente, com orçamento e a lista de tools que ela pode usar, que é o motivo de ter um gateway.
- O MCP segue sem autenticação, e dentro da `agentes-net` qualquer container que entre na rede o alcança. O gateway não protege esse caminho.
- Só testei uma tool de dados abertos. As de cotação e de notícias dependem das chaves da Brapi e da Tavily, e ainda não passaram pelo gateway.
- Não decidi quando o cadastro deixa de ser feito pela interface e vira arquivo versionado.
- O A2A e o segundo servidor MCP, o do RAG, ainda não existem. Os blocos deles estão comentados no `config.yaml` esperando o primeiro agente real para registrar.
