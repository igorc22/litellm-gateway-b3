# Um gateway na frente de tudo: as decisões por trás do LiteLLM do ecossistema

Montei este ambiente para ter um ponto único entre os agentes e o que eles consomem: modelos de linguagem, servidores MCP e outros agentes por A2A. Eu também queria aprender a operar o LiteLLM de verdade, com peças reais do ecossistema atrás dele em vez de exemplos de documentação. A primeira peça foi o servidor MCP da B3, e a segunda foi o agente do pipeline, por A2A.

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

Cadastrei o servidor pela interface do LiteLLM, com transporte HTTP e sem autenticação. Esse caminho grava no Postgres, e confirmei reiniciando o gateway: o servidor continuou lá, e a linha estava na tabela de servidores MCP do banco do LiteLLM. O agente A2A seguiu o mesmo caminho.

O que eu escrever no `config.yaml` não vai para o banco, e quem edita pela interface não enxerga o que veio do arquivo. Os dois caminhos convivem, mas eu preciso escolher uma fonte para cada coisa. Cheguei a deixar blocos de exemplo para MCP e A2A comentados no arquivo, esperando o primeiro registro real, e depois os apaguei: com a interface eu vejo o efeito de cada campo na hora, e é isso que eu quero enquanto aprendo. Quando tudo estiver configurado, passo os cadastros para o `config.yaml`, porque aí o ambiente sobe pronto e dá para repetir a execução sem refazer cada cadastro à mão. Até lá, um `down -v` apaga o volume do Postgres e leva os cadastros junto, algo que preciso lembrar ao mexer no ambiente.

## O prefixo que o gateway põe nas tools

Ao listar as tools pelo gateway, cada nome vem com o alias do servidor na frente: `b3_finance-get_stock_quote`, e não `get_stock_quote`. A chamada que fiz pelo gateway, com uma tool de indicadores do Banco Central que não exige chave, voltou sem erro, então o caminho completo funciona.

O prefixo tem uma consequência para a migração. Quando o pipeline passar a usar o gateway, o nome da tool muda no cliente, e a flag que desliga o gateway precisa devolver o nome original. Os prompts e os testes que citam o nome da tool entram na mesma conta.

## O agente do pipeline entra por A2A

O pipeline expõe um servidor A2A que roda como serviço próprio no compose dele, dentro da `agentes-net` com o apelido `pipeline-b3`, e publica o Agent Card no endereço padrão. Cadastrei esse agente na aba Agents da interface apontando para `http://pipeline-b3:10001`, a mesma lógica de apelido que já valia para o MCP.

O gateway não aceita, por padrão, uma URL de rede interna cadastrada pela interface. Eu podia desligar essa checagem, mas preferi liberar só o host do agente em `user_url_allowed_hosts`, no `config.yaml`: uma lista curta mantém a proteção para qualquer outro endereço, ao custo de acrescentar um apelido a cada agente novo. É o único pedaço do cadastro A2A que mora no arquivo.

A interface mostra o agente como pendente de configuração. O servidor está de pé e responde, então o aviso não vem dele: a interface o exibe enquanto o agente não tem chave virtual associada nem JWT configurado, e deve sumir quando eu criar a chave.

## A memória da carteira mora no banco `agentes`

O orquestrador de carteira passou a guardar memória entre um diagnóstico e outro: o perfil que o investidor declarou, o último diagnóstico calculado e as teses dele, com busca por semelhança. O banco `agentes` existia para isso desde o começo, com o pgvector ligado, mas ficava só na rede privada deste compose, onde nenhum outro projeto chegava.

Coloquei o Postgres também na `agentes-net`, com o apelido `postgres-agentes`, e criei um papel só para a carteira. Ele entra no banco `agentes`, num schema próprio, e não consegue abrir o banco `litellm`, onde estão chaves e gastos, porque tirei o acesso público dos bancos `litellm` e `postgres`. O superusuário segue sendo o do gateway, e a carteira nunca o vê.

Considerei três caminhos para o banco da carteira:

- Um SQLite no volume do container da carteira, que dispensava mexer aqui, mas deixava o pgvector e o isolamento entre coleções sem prova, e viraria um passo a jogar fora.
- Um Postgres próprio no compose da carteira, que duplica banco, backup e senha num ecossistema que já tem um.
- O banco `agentes` deste compose, que já tinha a extensão e foi pensado para isso.

Fiquei com o terceiro. O custo é que o Postgres agora fica ao alcance de qualquer container da `agentes-net`, protegido só pela senha de cada papel. Para um projeto de estudo isso basta.

O papel nasceu de um script em `postgres/migracoes/`, rodado à mão, e não do `init`. O `init` só roda com o volume vazio, e recriar o volume apagaria chaves virtuais, gastos e cadastros de MCP e A2A. O script confere antes de criar, então pode rodar de novo, e fixa o `search_path` do papel no schema da carteira, para as tabelas que o LangGraph cria no primeiro uso caírem lá e não no `public`.

## O que foi feito pela interface agora sobe sozinho

Até aqui, quem clonasse o ecossistema e subisse o gateway ficaria sem o servidor MCP, sem os agentes A2A, sem o time e sem as chaves, porque tudo isso eu tinha cadastrado pela interface, e a interface grava só no Postgres. Levantei esses itens, um por um, lendo a API de administração e os projetos que dependem do gateway, e separei o que o arquivo de configuração aceita do que só a API cria.

O servidor e os agentes foram para um arquivo próprio, incluído no de configuração. O servidor mantém o id que já tinha no banco, para as chaves continuarem apontando para ele. O time e as chaves ficaram num script que lê uma descrição em YAML e chama a API. Ele procura cada item pelo alias e só muda o que difere, então rodar de novo não duplica nada, e cria cada chave com o valor que o projeto dono já tem no próprio `.env`, para nenhum `.env` precisar mudar depois. O script nunca mostra chave: até as mensagens de erro do gateway, que às vezes ecoam o que receberam, passam por uma troca antes de aparecer.

Testei num segundo gateway, com outro nome de projeto, volume próprio e fora da rede do ecossistema, para não disputar nome com o que está em uso. A primeira tentativa falhou de um jeito útil: a chave não podia pedir o servidor MCP porque o time dela não o liberava, uma permissão que eu também tinha marcado pela interface sem perceber. Com ela na descrição, o bootstrap criou tudo, a segunda execução não mudou nada, e o servidor e os agentes vieram do arquivo.

## Um juiz contra recomendação, só observando

A carteira tem um detector em código que pega recomendação dita do jeito óbvio, mas deixa passar juízo dito de outro modo, como "exige cautela na alocação" ou "a carteira fica mais diversificada". Para isso pus um segundo filtro aqui: um modelo juiz que lê a resposta e dá uma nota contra um critério escrito em português.

O juiz mora em arquivo, incluído no de configuração, e roda só registrando: julga depois que a resposta sai, sem atrasar nem bloquear, e o veredito fica nos logs de gasto da chamada. Eu queria ligá-lo à chave da carteira, mas guardrail por chave é recurso da versão paga, e o gateway recusa sem licença. O caminho que sobrou foi a própria carteira pedir o juiz em cada chamada, que o gateway aceita. O custo é que o filtro deixa de ser imposto aqui e passa a depender de quem chama.

Dois detalhes da versão me custaram tempo. Os pesos dos critérios precisam somar 100, e com peso errado o gateway sobe sem o juiz e só avisa no log, o que é fácil de não ver porque a listagem continua mostrando o guardrail. E a chamada do próprio juiz não entra nos logs de gasto, então o custo dele só aparece na conta do provedor.

## O que ainda não resolvi

Os aliases de modelo estão configurados e nenhum recebeu uma chamada real, porque as chaves de Gemini, Claude e LangSmith ainda estão vazias no `.env`. Também não conferi os identificadores de Claude e do embedding no catálogo dos provedores. O callback do LangSmith está ligado sem nenhum trace enviado, e o fallback entre provedores nunca foi disparado, então os dois são hoje apenas configuração.

Fora os modelos, ficam estas pendências:

- Tudo o que chamei até aqui usou a chave de administrador. Falta uma chave virtual por agente, com orçamento e a lista de tools que ela pode usar, que é o motivo de ter um gateway.
- O MCP segue sem autenticação, e dentro da `agentes-net` qualquer container que entre na rede o alcança. O gateway não protege esse caminho.
- Só testei uma tool de dados abertos. As de cotação e de notícias dependem das chaves da Brapi e da Tavily, e ainda não passaram pelo gateway.
- O agente A2A está cadastrado, mas nenhuma chamada passou por ele, e ele ainda não tem chave virtual. Falta também propagar o trace context nessa chamada, para o LangSmith juntar os dois lados.
- Passar os cadastros da interface para o `config.yaml` fica para quando tudo estiver configurado. Ainda não defini o que entra primeiro nem como migrar sem perder o que já está no banco.
- O segundo servidor MCP, o do RAG, ainda não existe. Quando existir, ele entra pela interface, como o primeiro.
- O Postgres na `agentes-net` responde a qualquer container da rede que tenha a senha de um papel. Se outro projeto ganhar papel próprio, cada um precisa do seu schema e do seu script em `postgres/migracoes/`.
- O gateway em uso ainda lê o servidor e os agentes do banco. Para valer o arquivo, o cadastro da interface tem de sair, porque um registro no banco com o mesmo nome vence o do arquivo, e as chaves precisam apontar para o id novo dos agentes.
- O juiz contra recomendação não bloqueia e depende de a carteira pedi-lo. Para impor, as saídas são a licença paga ou ligá-lo a toda chamada, o que inclui as do pipeline.
