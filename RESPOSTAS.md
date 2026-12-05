# RESPOSTAS - ICEIBank

## Sprint 1

### Parte B - Relogio de Lamport (secao 6.4)

**1. Por que `max(contador_local, timestampRecebido) + 1` ao receber, em vez de adotar o timestamp recebido diretamente?**

Porque o relogio de Lamport precisa preservar a ordem causal em ambas as direcoes: o evento de recebimento tem que ficar depois de todos os eventos locais que ja aconteceram nesta agencia (por isso o `max` com o contador local - se a agencia ja estava em um contador mais alto, adotar cegamente o timestamp recebido faria o novo evento parecer que aconteceu "antes" de eventos locais que na verdade o precederam) e tambem depois do evento de envio na outra ponta (por isso o `+1` sobre o maior dos dois - garante que o recebimento sempre tem um timestamp estritamente maior que o do envio que o causou). Adotar o timestamp recebido diretamente quebraria a primeira garantia; usar so o contador local sem olhar o recebido quebraria a segunda.

**2. Agencia 0 esta no contador 10 e recebe uma mensagem com timestamp 3. Qual o novo valor?**

`max(10, 3) + 1 = 11`. O timestamp recebido (3) e descartado no sentido de nao "voltar" o relogio - ele so serve para eventualmente empurrar o contador para frente, nunca para atrasa-lo. Isso implica que uma agencia que processa muitos eventos rapidamente (contador alto) praticamente nunca tem seu relogio puxado para tras por uma agencia mais lenta: o `max` garante que o relogio de cada processo e monotonicamente crescente, independente da velocidade das outras agencias. Por outro lado, uma agencia lenta (contador baixo) que recebe uma mensagem de uma agencia rapida tem seu contador "empurrado para frente" de uma vez (no exemplo, se fosse o inverso - agencia lenta no 3 recebendo de uma rapida no 10 - ela pularia para 11), o que mostra que o relogio logico nao mede "quantos eventos essa agencia processou", so a ordem causal.

### Parte D - Transferencias (secao 8.3)

**1. Por que a transferencia local nao precisa de `ao_enviar()`/`ao_receber()`, mas a transferencia entre agencias precisa?**

`ao_enviar()`/`ao_receber()` existem para sincronizar o relogio logico quando ha uma mensagem real cruzando a fronteira entre dois processos independentes - e so nesse caso que um processo precisa "aprender" sobre o progresso do relogio do outro. Na transferencia local, debito e credito acontecem dentro do mesmo processo (mesma agencia, mesmo `RelogioLamport`), entao os dois eventos ja compartilham o mesmo contador e `evento_local()` sozinho ja garante que o credito recebe um timestamp maior que o debito - nao ha nenhuma mensagem sendo enviada para fora, entao nao ha nada para "enviar" ou "receber" logicamente. Na transferencia entre agencias, o debito acontece no relogio da agencia de origem e o credito acontece no relogio de outra agencia (outro processo, outro contador); sem `ao_enviar()` no lado de quem chama e `ao_receber()` no lado de quem atende, o relogio da agencia de destino nao teria como saber que o evento de credito precisa ficar causalmente depois do debito que o originou.

**2. Reproduzindo a falha conhecida (agencia de destino derrubada): o saldo da origem foi revertido?**

Nao. O saldo da conta de origem (conta 0, agencia 0) foi debitado normalmente (de 130 para 105) antes da tentativa de chamada REST para a agencia de destino, e como a chamada falhou (`httpx.HTTPError`, agencia 1 fora do ar), a resposta foi 502 mas o debito ja aplicado nao foi desfeito - o `except` so registra o evento `TRANSFERENCIA_FALHOU` no log, sem nenhum rollback do saldo. Em termos de consistencia bancaria, isso e uma violacao real de atomicidade: a operacao "transferir" deveria ser tudo-ou-nada (debitar e creditar juntos, ou nenhum dos dois), mas aqui ela fica parcialmente aplicada - o dinheiro sai da conta de origem e nao chega a lugar nenhum, ate que a agencia de destino volte e algum processo manual (ou, no Sprint 4, um mecanismo automatico) resolva a inconsistencia.

**3. Duas formas possiveis de corrigir isso no Sprint 4 (em alto nivel):**

- **Two-Phase Commit (2PC):** um coordenador (poderia ser a propria agencia de origem) primeiro pergunta a agencia de destino se ela esta pronta para receber o credito ("prepare"), sem aplicar nada ainda; so depois que AMBAS as agencias confirmam que estao prontas e que o debito e o credito podem ser aplicados, o coordenador manda o "commit" para as duas. Se qualquer uma falhar na fase de preparacao, ninguem aplica nada e a transferencia e abortada por completo - nunca fica parcialmente aplicada.
- **Saga (compensacao):** a transferencia e tratada como uma sequencia de passos locais, cada um com uma acao compensatoria associada. O debito e aplicado normalmente, mas se o passo seguinte (creditar na agencia de destino) falhar, um passo de compensacao e disparado automaticamente para desfazer o debito (devolver o valor a conta de origem), em vez de deixar a inconsistencia registrada so no log para resolucao manual como acontece hoje.

### Parte E - Linha do tempo (secao 10.3)

**Observacao (passo 3 da tarefa):** rodando `mesclar_logs.py` depois de criar uma conta em cada uma das 3 agencias (sem nenhuma transferencia entre elas ainda) e depois um deposito independente em duas agencias diferentes, a linha do tempo unificada mostrou:

```
[Lamport 1] (...T00:51:18...) agencia-0 - CRIAR_CONTA {id: 0, ...}
[Lamport 1] (...T00:51:20...) agencia-1 - CRIAR_CONTA {id: 1, ...}
[Lamport 1] (...T00:51:22...) agencia-2 - CRIAR_CONTA {id: 2, ...}
[Lamport 2] (...T00:51:22.383109...) agencia-0 - DEPOSITO {id: 0, valor: 10, ...}
[Lamport 2] (...T00:51:22.383109...) agencia-2 - DEPOSITO {id: 2, valor: 10, ...}
[Lamport 3] (...) agencia-0 - TRANSFERENCIA_DEBITO {id_origem: 0, id_destino: 1, valor: 15}
[Lamport 5] (...) agencia-1 - TRANSFERENCIA_CREDITO_REMOTO {id_conta: 1, valor: 15, origem_agencia: 0}
```

**1. O que significa ver dois eventos com timestamps diferentes, sem saber se um influenciou o outro?**

Significa que a unica garantia que o relogio de Lamport da e em uma direcao so: se A aconteceu antes de B causalmente, entao `timestamp(A) < timestamp(B)`. Ele nao garante a volta - ou seja, ver `timestamp(A) < timestamp(B)` NAO prova que A causou ou influenciou B; pode ser so uma coincidencia da ordem em que os contadores avancaram em processos completamente independentes. Na pratica, isso significa que a linha do tempo unificada por Lamport e util para reconstruir uma ordem *consistente com* a causalidade (nunca inverte uma relacao causal real), mas nao e confiavel para *inferir* causalidade a partir dos numeros sozinhos - seria preciso ir ao conteudo dos eventos (ex.: um `TRANSFERENCIA_CREDITO_REMOTO` citando explicitamente a `origem_agencia` e o `id_origem`) para saber se ha uma relacao real.

**2. Os empates observados (Lamport 1 entre as 3 agencias, Lamport 2 entre agencia-0 e agencia-2) sao causalmente relacionados ou concorrentes? A ordem por `hora_parede` bate com a ordem por Lamport?**

Sao genuinamente concorrentes: as 3 contas foram criadas em 3 processos que, ate aquele momento, nunca haviam trocado nenhuma mensagem entre si - nao ha nenhuma cadeia de `ao_enviar`/`ao_receber` conectando esses eventos, entao nao existe "antes" ou "depois" causal entre eles, so o acaso de todos comecarem do mesmo contador inicial (0) e serem o primeiro evento de cada processo. A `hora_parede` mostra isso claramente: os 3 eventos empatados em Lamport 1 tem horarios de parede bem diferentes (`00:51:18`, `00:51:20`, `00:51:22` - quase 4 segundos de diferenca no mundo real, porque cada `Invoke-RestMethod` foi disparado em sequencia manualmente), enquanto o Lamport os trata como se fossem "do mesmo instante logico". Ja o empate em Lamport 2 (`agencia-0` e `agencia-2`, ambos DEPOSITO) tem `hora_parede` praticamente identica ate o microssegundo (`00:51:22.383109` nos dois) - pura coincidencia de velocidade de execucao, nao prova nem contradiz nada sobre a relacao causal. Ou seja: a ordem por hora de parede NAO bate de forma confiavel com a ordem por Lamport (nem deveria) - Lamport ordena por causalidade logica, hora de parede ordena por relogio fisico, e as duas coisas so coincidem quando processos que se comunicam entre si tambem estao com os relogios fisicos bem sincronizados, o que nao e garantido em um sistema distribuido real.

**3. O relogio de Lamport sozinho seria suficiente para distinguir com certeza "A e B sao concorrentes" de "A aconteceu antes de B"? Por que isso motiva o relogio vetorial?**

Nao. Como mostrado acima, dois eventos com o MESMO timestamp de Lamport sao claramente concorrentes (isso o Lamport ate ajuda a perceber, embora indiretamente, ja que se fossem causalmente relacionados um teria estritamente que ser maior que o outro), mas dois eventos com timestamps DIFERENTES podem ser tanto causalmente relacionados quanto concorrentes - o relogio de Lamport, sozinho, nao tem como diferenciar esses dois casos so olhando os numeros. Isso e exatamente a limitacao que motiva o relogio vetorial (Sprint 2): em vez de um unico contador escalar por processo, cada processo mantem um vetor com um contador para CADA processo do sistema, o que permite comparar dois timestamps e concluir com certeza se um domina o outro em todas as posicoes (causalmente relacionados) ou se nenhum domina o outro em todas as posicoes (genuinamente concorrentes) - uma garantia bidirecional que o relogio escalar de Lamport nao oferece.

### Parte F - Autenticacao JWT (secao 11.3)

**Decisoes de design (exigidas pela secao 11.1):**

- **Credenciais:** `id_conta` + `senha`. A conta E a identidade - nao existe um cadastro de "usuario" separado no sistema, entao reaproveitar o id da conta como identificador de login evita inventar uma tabela paralela de usuarios. A senha e definida no proprio `POST /contas` (que virou, na pratica, o "cadastro").
- **`POST /contas` continua uma rota publica (sem JWT), mesmo a secao 11.1 listando "criar conta" entre as rotas que devem exigir token.** Isso e uma decisao deliberada: com o modelo de credencial escolhido (a propria conta e a identidade), exigir um JWT para criar a primeira conta seria um paradoxo de bootstrap - nao existe nenhum jeito de obter um token antes de existir pelo menos uma conta com senha. `POST /contas` funciona como uma rota de "cadastro" (signup), analoga a de qualquer aplicacao real onde o cadastro nao exige estar logado. Todas as outras rotas que leem ou modificam uma conta ja existente (`GET /contas/{id}`, depositar, sacar, transferir, historico, limite) exigem JWT normalmente.
- **Chamada interna `creditar-remoto`:** usa um cabecalho `X-Internal-Secret` comparado com um segredo compartilhado entre as 3 agencias (mesmo `config.py`), em vez de reaproveitar o JWT de usuario. Justificativa: essa chamada e um hop agencia-para-agencia que acontece depois que o debito ja foi autorizado localmente (o dono da conta de origem ja provou sua identidade via JWT na chamada `/transferencias`); nao existe uma "conta" fazendo a chamada para a outra agencia, entao um JWT de usuario seria a forma errada de modelar essa confianca - e um dominio de confianca diferente (servico-para-servico), tratado como tal.

**1. Diferenca entre autenticacao e autorizacao. A implementacao verifica so uma, ou as duas? Um usuario autenticado consegue sacar de uma conta que nao e dele?**

Autenticacao e confirmar QUEM esta fazendo a chamada (o JWT prova que a pessoa possui as credenciais de uma conta valida); autorizacao e decidir O QUE essa identidade pode fazer. A implementacao verifica as duas, em camadas separadas: a dependencia `get_id_conta_autenticada` (em `security.py`) so autentica (decodifica e valida o token, sem olhar para qual conta esta sendo acessada); a dependencia `exigir_dono` (rotas com `{id_conta}` no path) e a checagem manual em `transferir` (`body.id_origem != id_autenticado`) sao a autorizacao, aplicadas em cima da autenticacao. Com essas duas camadas, um usuario autenticado **nao** consegue sacar, depositar, consultar ou alterar o limite de uma conta que nao e dele - a tentativa retorna `403 Forbidden` (testado no Cenario 3, secao de evidencias). Numa transferencia, ele so pode ser a conta de ORIGEM (o dono decidindo mandar dinheiro), mas pode mandar para qualquer conta de destino - o que faz sentido, ja que "receber uma transferencia" nao deveria exigir autorizacao de quem recebe.

**2. Por que o servidor nao precisa consultar um banco de dados para validar a assinatura de um JWT a cada requisicao? Implicacoes para escalabilidade comparado a sessoes em memoria?**

Porque a assinatura do JWT (HMAC-SHA256 com a `JWT_SECRET_KEY`) e uma funcao matematica que qualquer instancia que conheca o segredo consegue recalcular e comparar localmente, sem nenhuma consulta externa - o token carrega dentro dele mesmo tudo que o servidor precisa saber (`sub`, `iat`, `exp`), so protegido contra adulteracao pela assinatura. Isso e bem diferente de sessoes guardadas em memoria (ou em um banco) no servidor, onde cada requisicao precisaria bater em um armazenamento compartilhado para confirmar que aquela sessao ainda existe e e valida. Em termos de escalabilidade, isso significa que JWT e "stateless": qualquer uma das 3 agencias (ou N replicas futuras de uma mesma agencia) consegue validar o mesmo token sem precisar sincronizar estado de sessao entre elas, o que elimina um ponto de gargalo/dependencia compartilhada - o custo e que, ao contrario de uma sessao em banco, nao da pra revogar um token individual antes do `exp` sem alguma estrutura adicional (ex.: uma blacklist), porque nenhum servidor "sabe" que aquele token deveria parar de ser aceito.

**3. O que aconteceria se a chave secreta do JWT vazasse?**

Qualquer pessoa de posse da chave secreta conseguiria forjar tokens validos para QUALQUER conta (bastaria montar um payload `{"sub": "<id_conta_qualquer>", "exp": <futuro>}` e assinar com a chave vazada), sem precisar saber a senha de ninguem - ja que a validacao do token so confere a assinatura, nao volta a checar a senha original. Isso quebraria completamente a autenticacao do sistema: um atacante poderia se passar por qualquer conta e, dado que a autorizacao inteira depende de "o token e desta conta", teria acesso irrestrito para sacar, transferir e alterar o limite de qualquer conta do banco. A mitigacao e tratar a chave como segredo real (nunca commitar no repositorio - por isso `JWT_SECRET_KEY` vem de variavel de ambiente com um default so de desenvolvimento), e ter um plano de rotacao de chave caso vaze (o que invalidaria todos os tokens emitidos ate entao, forcando reautenticacao geral).

### Parte G - Frontend (secao 12.3)

**Nota tecnica:** a API precisou ganhar `CORSMiddleware` (em `agencia/app/main.py`) para aceitar chamadas vindas de outra origem (o frontend em `http://localhost:5173`, servido pelo Vite, e um processo completamente separado da agencia em `http://localhost:4000`) - sem isso, o navegador bloqueia a requisicao antes mesmo dela chegar na API (erro de preflight). `allow_origins=["*"]` foi usado porque a autenticacao e via header `Authorization: Bearer` (nao cookie), entao nao ha risco de CSRF que a restricao de origem normalmente mitigaria.

**Tela de cadastro:** alem do login, o frontend ganhou uma pagina `/cadastro` que chama `POST /contas` diretamente (rota publica, ver justificativa na Parte F) - o formulario pede numero da conta, nome, senha e deposito inicial opcional, junto com o mesmo seletor de agencia do login (a conta precisa ser criada na agencia correta, regra `id % 3`). Ao concluir, redireciona para `/login` ja com o numero da conta preenchido e uma mensagem de sucesso.

**Identidade visual:** paleta azul claro/roxo/branco (tokens CSS em `index.css` - `--azul`, `--roxo`, `--gradiente-primario`), fonte "Plus Jakarta Sans", cartoes com sombra suave e cantos arredondados, e uma barra lateral de navegacao (`components/AppShell.jsx`, com icones em `components/icons.jsx`) para as paginas autenticadas, inspirada em aplicativos bancarios (saldo em destaque com opcao de ocultar, acoes rapidas com icones, extrato estilizado como lista de transacoes com cor por credito/debito, limite diario com barra de progresso). A barra lateral colapsa para uma faixa horizontal com rolagem em telas estreitas.

**Pagina de perfil:** `/perfil` (acessada pelo avatar/numero da conta na barra lateral) reune nome, numero da conta, agencia atual, saldo e limite diario num só lugar, com atalhos para ajustar o limite, ver o extrato ou sair - nao ha edicao de dados aqui, ja que a API nao expoe nenhum endpoint para alterar nome/senha neste sprint.

**1. Como o frontend "lembra" de reenviar o token em cada requisicao depois do login?**

O token retornado por `/auth/login` e guardado no `localStorage` do navegador (`api/client.js`, funcao `setSessao`), que persiste entre navegacoes de pagina (ao contrario de uma variavel em memoria, que se perderia a cada re-render). Toda chamada feita atraves do wrapper `request()` do `api/client.js` le esse token do `localStorage` e anexa automaticamente o cabecalho `Authorization: Bearer <token>` antes de disparar o `fetch` - as paginas (`DepositoPage`, `SaquePage`, etc.) nunca lidam com o token diretamente, so chamam `api.depositar(...)`, `api.sacar(...)` etc., e o cabecalho e injetado de forma transparente.

**2. Se o token expirar no meio de uma operacao, o que acontece?**

A API responde `401` com `{"erro": "Token expirado."}`. O wrapper `request()` intercepta qualquer resposta `401` numa chamada autenticada e chama `limparSessao()` automaticamente (apaga o token do `localStorage`), alem de lancar um `ApiError` com a mensagem do backend. A pagina que fez a chamada captura esse erro no seu `try/catch` e exibe a mensagem via `ErrorBanner` - ou seja, a pessoa usuaria VE a mensagem de erro (nao e um erro generico silencioso), mas nesta implementacao ela precisa navegar manualmente de volta para `/login` depois disso (o `ProtectedRoute` so bloqueia a entrada em rotas protegidas numa navegacao nova, nao redireciona automaticamente uma pagina ja aberta no meio de uma operacao falha). Isso e uma limitacao conhecida da implementacao atual - o ideal seria o `ApiError` de 401 disparar um redirecionamento automatico para `/login`, o que nao foi implementado neste sprint.

**3. Onde ficam o Model, a View e o Controller no frontend?**

- **Model:** `src/api/client.js` (as funcoes de acesso a API e o estado persistido - token, id da conta, URL da agencia - no `localStorage`) e os dados retornados pela API que cada pagina guarda em `useState` (ex.: `conta`, `eventos`, `limite`).
- **View:** o JSX de `src/pages/*.jsx` e `src/components/*.jsx` - a parte puramente de apresentacao (formularios, tabelas, banners de erro/sucesso).
- **Controller:** os handlers de submit de cada pagina (`aoSubmeter`, `carregarSaldo`, etc.) e o `AuthContext` (`src/context/AuthContext.jsx`), que orquestram a chamada ao Model (`api.*`) e atualizam o estado que a View renderiza.

A separacao e razoavelmente clara porque cada pagina segue o mesmo padrao (estado + handler + JSX no mesmo arquivo), mas nao e uma separacao arquitetural rigida como um MVC de backend - em uma aplicacao React idiomatica, Model/View/Controller tendem a ficar mais entrelacados dentro do proprio componente do que em camadas de arquivos totalmente separadas; o `api/client.js` isolado e o `AuthContext` compartilhado sao os pontos onde essa separacao fica mais explicita.

### Funcionalidade adicional

Foram implementadas duas funcionalidades adicionais (alem do minimo de uma exigido pela secao 2.1), cada uma com commit e evidencia proprios.

#### 1. Historico de transacoes por conta

**O que faz:** `GET /contas/{id}/historico` (protegido por JWT + dono da conta) retorna a lista de eventos registrados para uma conta especifica, do mais recente para o mais antigo, com dois filtros opcionais via query string: `limit` (quantidade maxima de eventos) e `tipo` (ex.: `?tipo=SAQUE` retorna so os saques).

**Como foi implementada:** reaproveita o log de eventos ja existente (`agencia/data/eventos-agencia-{N}.jsonl`) em vez de criar uma estrutura de dados nova. O metodo `RegistroEventos.listar_eventos()` le o `.jsonl` da propria agencia e filtra as linhas cujo campo `detalhes` referencia a conta pedida, em qualquer uma das chaves usadas pelos diferentes tipos de evento (`id`, `id_origem`, `id_destino`, `id_conta`). Isso funciona sem precisar consultar outras agencias: pelo particionamento (secao 5 do roteiro), so a agencia dona de uma conta grava eventos que a referenciam - o debito de uma transferencia e gravado pela agencia de origem, o credito remoto e gravado pela agencia de destino no proprio arquivo dela para a propria conta dela.

**Por que essa escolha:** e a funcionalidade que mais aproveita trabalho ja feito na Parte B (o registro de eventos ja existia para fins de auditoria/linha do tempo) e reforca visualmente, no dia a dia de quem usa o sistema, o mesmo conceito central do sprint - o carimbo de relogio de Lamport em cada operacao - agora exposto como uma feature de produto (extrato) e nao so como log interno.

**Evidencia:** `evidencias/sprint1/extra-historico/funcionalidade-adicional-historico.png`.

#### 2. Limite diario configuravel de saque/transferencia

**O que faz:** cada conta tem um limite diario de saque/transferencia (valor default de `R$ 1000,00`, definido em `config.DEFAULT_LIMITE_DIARIO`), que soma o total sacado + transferido (na ponta de origem) ao longo do dia corrente e bloqueia a operacao quando o total ultrapassaria o limite - mesmo que o saldo em conta seja suficiente. O dono da conta pode consultar (`GET /contas/{id}/limite`) e alterar (`PUT /contas/{id}/limite`) o proprio limite a qualquer momento.

**Como foi implementada:** a `Conta` (`models/conta.py`) ganhou 3 campos: `limite_diario`, `uso_diario` (quanto ja foi usado hoje) e `data_uso_diario` (para saber quando resetar). O metodo `consumir_limite_diario(valor)` reseta `uso_diario` para 0 automaticamente se `data_uso_diario` for de um dia anterior (reset "preguicoso", sem precisar de nenhum scheduler rodando em background), e levanta `LimiteExcedidoError` se `uso_diario + valor > limite_diario`. Esse metodo e chamado exclusivamente no lado do DEBITO - em `sacar` e no debito de `transferir` - nunca em `depositar` nem no credito (local ou remoto) de uma transferencia recebida, ja que o limite existe para conter o quanto uma conta pode *tirar* dinheiro, nao o quanto pode receber. Uma rejeicao por limite gera um evento (`SAQUE_REJEITADO_LIMITE` ou `TRANSFERENCIA_REJEITADA_LIMITE`) carimbado com `relogio.evento_local()`, no mesmo espirito do `TRANSFERENCIA_FALHOU` ja existente na Parte D - toda tentativa relevante fica registrada, mesmo as que nao se concretizam. O saldo so e debitado depois que a checagem de limite passa, entao uma tentativa rejeitada nunca deixa a conta com saldo debitado por engano.

**Por que essa escolha (e por que diario, nao por operacao):** entre as duas variantes sugeridas pelo roteiro (limite por operacao ou por dia), o limite diario foi escolhido por exigir estado que persiste entre chamadas (ao contrario de um limite por operacao, que e uma comparacao sem memoria) - e um exercicio mais realista de regra de negocio com estado, e mais parecido com como bancos de verdade implementam limite de saque diario.

**Evidencia:** `evidencias/sprint1/extra-limite/funcionalidade-adicional-limite.png`.

## Sprint 2

### Parte B - Relogio vetorial (secao 6.4)

**1. Com 3 agencias, o vetor tem 3 posicoes. Se o sistema crescesse para 10, o que aconteceria com o tamanho de cada vetor? Isso e um problema?**

O vetor cresce linearmente com o numero de agencias (processos) do sistema - com 10 agencias, cada vetor (e cada mensagem que carrega um, via `ao_enviar`/`ao_receber`) passaria a ter 10 posicoes em vez de 3. Isso nao e um problema de corretude - o algoritmo funciona perfeitamente para qualquer N -, mas e um problema real de escalabilidade: o overhead de espaco cresce O(N) por mensagem e por evento gravado no log, o que fica caro (ou proibitivo) em sistemas com centenas ou milhares de processos - exatamente o cenario que motivou os artigos originais de Fidge e Mattern a proporem otimizacoes. Na pratica, sistemas de grande escala evitam carregar um vetor completo em toda mensagem usando aproximacoes (ex.: relogios de Lamport combinados com particionamento, dotted version vectors, ou rastrear so um subconjunto de processos "interessados" em vez do sistema inteiro).

**2. `V1 = [3, 1, 0]` e `V2 = [3, 2, 0]`: qual aconteceu primeiro, ou sao concorrentes?**

V1 aconteceu ANTES de V2. Comparando posicao a posicao: `3<=3`, `1<=2`, `0<=0` - V1 e menor ou igual a V2 em TODA posicao, e os vetores sao diferentes, entao V1 dominou. (Confirmado pelo teste automatizado `test_antes` em `tests/test_relogio_vetorial.py`.)

**3. `V1 = [3, 1, 0]` e `V2 = [1, 3, 0]`: qual aconteceu primeiro, ou sao concorrentes?**

Sao CONCORRENTES. Nem V1 domina V2 (`3 > 1` na posicao 0 falha a condicao `V1<=V2`), nem V2 domina V1 (`3 > 1` na posicao 1 falha a condicao `V2<=V1`) - nenhum dos dois "viu" tudo que o outro tinha visto, entao nenhum pode ter causado o outro. (Confirmado pelo teste `test_concorrentes`.)

### Parte C - Publish/Subscribe entre agencias (secao 7.5)

**1. No passo 4 (agencia volta), o que aconteceu exatamente quando ela reconectou? A mensagem "sumiu" por falha da mensageria, ou por outro motivo?**

Reproduzi esse cenario com um RabbitMQ real (Docker local): derrubei a agencia 1, transferi da conta 0 para a conta 1 (resposta 200, mensagem publicada mesmo com a agencia 1 fora do ar), confirmei no RabbitMQ Manager que a mensagem ficou retida (`fila-agencia-1` com 1 mensagem *Ready*, 0 consumidores), e so entao subi a agencia 1 de novo **sem recriar a conta 1**. A mensagem NAO sumiu por falha da mensageria - pelo contrario, o RabbitMQ funcionou exatamente como esperado: a mensagem foi entregue automaticamente assim que o consumidor da agencia 1 reconectou. O problema foi outro: como as contas vivem so em memoria (um dict, sem persistencia em disco), quando o processo da agencia 1 morreu ele "esqueceu" a conta 1 - ela deixou de existir. Quando a mensagem finalmente chegou, o handler `aplicar_credito()` procurou a conta 1, nao encontrou, registrou o evento `CREDITO_REMOTO_FALHOU`, publicou uma confirmacao de falha de volta para a agencia de origem (que registrou `CREDITO_FALHOU`), e a propria mensagem foi rejeitada com `nack(requeue=False)`, caindo na dead-letter queue (`dlq-agencia-1`) em vez de ficar tentando reprocessar para sempre.

**2. Compare com o Sprint 1 (chamada REST direta): o que melhorou, o que continua sendo um problema em aberto?**

No Sprint 1, se a agencia de destino estivesse fora do ar no momento exato da chamada REST, a chamada falhava na hora (erro de conexao) e a mensagem era perdida definitivamente - nao havia nenhuma retencao ou retry. Agora, com RabbitMQ, a mensagem NUNCA se perde por indisponibilidade temporaria - ela fica gravada em disco pelo broker (fila durable + mensagem persistente, `delivery_mode=2`) ate alguem consumi-la, nao importa quanto tempo a agencia fique fora do ar. Isso resolve de verdade o problema da camada de transporte. O que continua em aberto e a diferenca entre "a mensagem nao se perde" e "o sistema esta correto": como o ESTADO da aplicacao (quais contas existem) ainda nao e durable, uma mensagem garantidamente entregue pode chegar a um destino que nao tem mais onde aplica-la. Ou seja, resolvemos a confiabilidade da entrega, mas nao a persistencia do estado - e essa lacuna so fecha de verdade com um banco de dados persistente (fora do escopo deste sprint) e, para garantir atomicidade completa entre debito e credito mesmo sob falha, com uma transacao distribuida de verdade (2PC/Saga), o assunto do Sprint 4.

**3. O consumidor de mensagens processa creditos sem verificar token JWT. Isso e um problema de seguranca?**

Em principio, sim - e uma superficie de ataque real: hoje, qualquer processo que consiga se conectar na mesma instancia RabbitMQ (com a `RABBITMQ_URL`) pode publicar diretamente uma mensagem com routing key `agencia.N.creditar` e a agencia de destino aplica o credito sem nenhuma verificacao de quem mandou aquilo - efetivamente "dinheiro de graca", sem nenhum debito correspondente em lugar nenhum. No ambiente de desenvolvimento (Docker local com `guest/guest`, ou uma instancia CloudAMQP pessoal cuja URL so o aluno conhece), o risco pratico e baixo porque ter acesso ao proprio broker ja equivale, na pratica, a "ser uma agencia" do sistema. Mas numa arquitetura de producao real isso seria um problema genuino, e a mitigacao seria parecida com a decisao tomada no Sprint 1 para a chamada REST direta entre agencias (o `X-Internal-Secret`): incluir na propria mensagem alguma forma de autenticacao/assinatura (ex.: um HMAC assinado com um segredo compartilhado so entre agencias) que o handler de credito verificasse antes de aplicar, ou isolar o acesso ao broker via rede/credenciais por agencia (cada agencia com seu proprio usuario RabbitMQ, com permissao de publicar so nas routing keys que faz sentido ela publicar).

### Parte D - Linha do tempo causal (secao 8.3)

**1. O que no relogio vetorial torna essa comparacao confiavel, algo que o Lamport nao permitia?**

O relogio de Lamport reduz toda a historia causal de um evento a um unico numero escalar - comparando dois numeros, so da para concluir "um e maior" ou "sao iguais", nunca se um realmente descende causalmente do outro ou se e so uma coincidencia de contagem entre processos independentes. O relogio vetorial, em vez de colapsar tudo num numero, preserva uma "impressao digital" separada do progresso de CADA processo (uma posicao por agencia). Comparar dois vetores posicao a posicao permite verificar a condicao completa "V1 domina V2 em TODAS as posicoes" - o que so e verdade se V1 realmente incorporou (via as regras de `ao_enviar`/`ao_receber`) tudo que V2 tinha visto ate aquele momento. E exatamente essa comparacao completa, e nao parcial, que garante detectar concorrencia com certeza: se nenhum vetor domina o outro em todas as posicoes, e matematicamente impossivel que um tenha causado o outro.

**2. Encontre, no seu teste, um par de eventos classificado como concorrente. Faz sentido?**

No meu teste, o script apontou (entre varios outros) o par `[agencia-0] CRIAR_CONTA ([1,0,0])` x `[agencia-1] CRIAR_CONTA ([0,1,0])`. Faz todo sentido: sao o primeiro evento de cada uma dessas duas agencias, criadas por dois comandos `Invoke-RestMethod` disparados manualmente em sequencia rapida, sem nenhuma mensagem trocada entre as duas agencias ate aquele ponto - nenhuma das duas "sabe" que a outra existe nesse momento, entao nao ha absolutamente nenhuma relacao de causa e efeito entre a criacao de uma conta e a da outra. Ja o par formado pelo debito (`TRANSFERENCIA_PUBLICADA`, vetor `[3,0,0]`) e o credito remoto correspondente (`TRANSFERENCIA_CREDITO_REMOTO`, vetor `[3,2,0]`) da mesma transferencia **nao** aparece entre os concorrentes - o `--causais` confirma que a relacao entre os dois e sempre ANTES, como esperado (o debito e a causa direta do credito).

**3. O algoritmo de comparacao e O(n^2). Isso seria um problema com milhoes de eventos? Como tornar mais escalavel?**

Sim, seria um problema serio - com 1 milhao de eventos, comparar todos os pares significa ~5*10^11 comparacoes, inviavel de rodar do zero a cada analise. Para escalar, algumas ideias em alto nivel: (1) nao comparar todos os pares "as cegas" - restringir a analise a eventos dentro de uma janela de tempo relevante, ja que eventos muito distantes no tempo real quase sempre ja tem uma ordem clara; (2) indexar eventos por processo e usar a monotonicidade de cada componente do vetor para podar comparacoes obviamente decididas sem processar o vetor inteiro; (3) processar de forma incremental/streaming (mesclar_logs.py hoje sempre rele e reprocessa o historico inteiro do zero), guardando o resultado de comparacoes ja feitas em vez de refazer tudo a cada execucao; (4) em sistemas reais de grande escala, normalmente nao se faz uma varredura O(n^2) exaustiva - usam-se estruturas de dados especializadas (bancos orientados a eventos, CRDTs) que ja mantem a ordem parcial organizada internamente.

### Funcionalidade adicional (Sprint 2)

O roteiro deste sprint exige pelo menos uma funcionalidade adicional (secao 2.1); foram implementadas as **4** sugeridas no roteiro, cada uma com commit e evidencia proprios.

#### 1. Dead-letter queue (DLQ)

**O que faz:** quando um credito remoto falha porque a conta de destino nao existe (o cenario da Parte C - agencia reiniciou e perdeu o estado em memoria), a mensagem correspondente e desviada para uma fila separada (`dlq-agencia-N`) em vez de ser descartada silenciosamente. Dois endpoints internos (protegidos pelo mesmo `X-Internal-Secret` do Sprint 1): `GET /interno/dlq` mostra (sem remover) as mensagens paradas, e `POST /interno/dlq/reprocessar` tenta reaplicar cada uma - util depois de recriar a conta que faltava.

**Como foi implementada:** a `fila-agencia-N` (a fila normal de credito) e declarada com os argumentos `x-dead-letter-exchange`/`x-dead-letter-routing-key` apontando para uma segunda exchange (`iceibank.dlx`) e uma fila `dlq-agencia-N`. Quando o handler `aplicar_credito()` decide rejeitar a mensagem (`nack(requeue=False)`, porque a conta nao existe), o proprio RabbitMQ redireciona automaticamente a mensagem para a DLQ - nenhum codigo especifico de "mover para a DLQ" precisou ser escrito, so a topologia correta. O reprocessamento reaproveita o MESMO handler `aplicar_credito()` usado pelo consumidor normal, garantindo que o comportamento (incluindo o dedupe por `id_transferencia` e a confirmacao publicada de volta) seja identico nos dois caminhos.

**Por que essa escolha:** e a funcionalidade que mais fecha o ciclo da limitacao conhecida descrita na propria secao 2 do roteiro (agencia reinicia, perde o estado, credito nao encontra onde ser aplicado) - em vez de so documentar o problema, ele fica com um caminho de recuperacao real.

**Bug real encontrado e corrigido durante o teste:** a primeira versao de `espiar_fila()`/`reprocessar_fila()` devolvia cada mensagem a fila (`nack` com `requeue=True`) uma a uma, dentro do mesmo loop de leitura - como so havia 1 mensagem de verdade na fila de teste, a mesma mensagem era lida e devolvida repetidamente ate o limite do loop, aparecendo 20 vezes duplicada na resposta de `GET /interno/dlq`. Corrigido consultando antes, via `queue_declare(passive=True)`, quantas mensagens existem de verdade, e so devolvendo todas ao final (depois de ler exatamente essa quantidade).

**Evidencia:** `evidencias/sprint2/extra-dlq/funcionalidade-adicional-dlq.png`.

#### 2. Confirmacao de entrega

**O que faz:** depois que a agencia de destino aplica (ou falha em aplicar) um credito remoto, ela publica um segundo evento de confirmacao de volta para a agencia de origem, que atualiza o status da transferencia (`PENDENTE` -> `CONFIRMADA` ou `FALHOU`) e registra isso no proprio log. O frontend consulta `GET /transferencias/{id_transferencia}` em polling (a cada 1s, por ate 15s) ate a transferencia sair de `PENDENTE`, mostrando "publicada - aguardando confirmacao" e depois "confirmada" (ou o motivo da falha) sem o usuario precisar atualizar a pagina.

**Como foi implementada:** a agencia de origem publica na routing key `agencia.<destino>.creditar` e passa a **tambem** consumir sua propria fila `fila-confirmacoes-agencia-N`, ligada a routing key `agencia.N.confirmacao`. A agencia de destino, apos processar o credito (com sucesso ou nao), publica de volta nessa routing key com `{sucesso, motivo, vetor_envio}` - o vetor viaja junto, entao a origem executa `ao_receber()` ao processar a confirmacao, fechando o ciclo causal completo (debito -> publicacao -> credito remoto -> confirmacao) no relogio vetorial.

**Por que essa escolha:** sem isso, a resposta HTTP de uma transferencia entre agencias vira so "foi publicada", e o usuario nunca saberia se o dinheiro realmente chegou (ou por que nao chegou) sem ir olhar o extrato da outra agencia manualmente - a confirmacao fecha esse ciclo de forma genuinamente assincrona, sem o cliente precisar ficar re-consultando as duas agencias.

**Evidencia:** `evidencias/sprint2/extra-confirmacao/funcionalidade-adicional-confirmacao.png`.

#### 3. Fila de auditoria

**O que faz:** um processo independente das 3 agencias (`python auditor.py`, nao participa do particionamento nem do relogio vetorial) escuta TUDO que e publicado na exchange `iceibank.eventos` - credito remoto, confirmacoes e alertas de saldo baixo, de qualquer agencia - e mantem um log central (`data/auditoria.jsonl`), alem de imprimir cada evento no console.

**Como foi implementada:** a exchange principal e do tipo *topic*, entao uma fila ligada com a routing key coringa `#` recebe copia de toda mensagem publicada nela, seja qual for a routing key especifica - o auditor nao precisa saber de antemao quais routing keys existem hoje ou vao existir no futuro (uma quinta funcionalidade que publicasse em outra routing key qualquer ja seria capturada automaticamente, sem alterar o auditor).

**Por que essa escolha:** e a demonstracao mais direta do padrao Publish/Subscribe do roteiro - "quem publica nao sabe (nem precisa saber) quem vai consumir" -, mostrando um consumidor inteiramente novo entrando no sistema sem qualquer mudanca nas 3 agencias existentes.

**Evidencia:** `evidencias/sprint2/extra-auditoria/funcionalidade-adicional-auditoria.png`.

#### 4. Notificacao de saldo baixo

**O que faz:** sempre que um debito (saque, ou o lado de origem de uma transferencia) faz o saldo de uma conta cruzar para baixo de um limite configuravel (`ICEI_SALDO_BAIXO_LIMITE`, default R$ 50), a agencia publica um alerta num topico separado (`alerta.saldo_baixo.N`). O dashboard do frontend mostra um aviso visivel com o saldo atual e o limite.

**Como foi implementada:** o alerta so dispara no CRUZAMENTO da fronteira (`saldo_antes >= limite > saldo_depois`), nunca a cada operacao - assim uma conta que ja esta abaixo do limite nao gera um alerta novo a cada saque subsequente. A propria agencia que publica o alerta tambem o consome (fila `fila-alertas-agencia-N`), guardando em memoria por conta; `GET /contas/{id}/notificacoes` expoe isso ao frontend. Mesmo sendo a mesma agencia publicando e consumindo, o alerta continua sendo uma mensagem de verdade (nao uma chamada de funcao direta) - e por isso que o auditor (funcionalidade 3) tambem consegue ve-lo sem qualquer acoplamento com essa funcionalidade.

**Por que essa escolha:** e a funcionalidade que mais reaproveita a infraestrutura de mensageria ja construida (mesma exchange, mesmo padrao de publicar/consumir) para resolver um problema de produto genuino (avisar a pessoa usuaria antes que o saldo acabe), sem precisar de nenhuma peca de infraestrutura nova.

**Evidencia:** `evidencias/sprint2/extra-saldo-baixo/funcionalidade-adicional-saldo-baixo.png`.

### Evidencias do Sprint 2 (indice)

Todos os prints foram feitos com a aplicacao rodando contra um RabbitMQ gerenciado no CloudAMQP (3 agencias + frontend + auditor), com `Get-Date` visivel no terminal ou a hora do sistema na barra de tarefas.

| Pasta | Arquivo | O que mostra |
|---|---|---|
| `parte-a-rabbitmq/` | `rabbitmq-topologia-exchanges.png` | Exchanges `iceibank.eventos` e `iceibank.dlx` (topic, duraveis) no RabbitMQ Manager |
| `parte-a-rabbitmq/` | `rabbitmq-topologia-filas.png` | Filas por agencia (`fila-agencia-N`, com DLX/DLK), DLQs, confirmacoes, alertas e auditoria |
| `parte-c-mensageria/` | `transferencia-assincrona.png` | Transferencia 0 -> 1 publicada (`PENDENTE`) e depois `CONFIRMADA`; logs das duas agencias com os vetores; saldo da conta 1 = 130 |
| `parte-c-mensageria/` | `resiliencia-fila-manager.png` | Agencia 1 fora do ar: `fila-agencia-1` retem 1 mensagem (*Ready*) |
| `parte-c-mensageria/` | `resiliencia-fila.png` | Transferencia respondida com 200 (`PENDENTE`) e, quando a agencia 1 volta, `CREDITO_REMOTO_FALHOU` (conta nao encontrada) |
| `parte-c-mensageria/` | `regressao-frontend.png` | Extrato no frontend (login por JWT) com o vetor de cada evento |
| `parte-d-linha-do-tempo/` | `linha-do-tempo-causal.png` | `mesclar_logs.py --causais`: pares concorrentes entre agencias e pares debito -> credito classificados como `ANTES` |
| `extra-dlq/` | `funcionalidade-adicional-dlq.png` | `GET /interno/dlq` com a mensagem parada em `dlq-agencia-1` |
| `extra-dlq/` | `funcionalidade-adicional-dlq-reprocessar.png` | Conta recriada, `POST /interno/dlq/reprocessar` (`aplicadas: 1`) e saldo da conta 1 = 115 |
| `extra-confirmacao/` | `funcionalidade-adicional-confirmacao.png` | Frontend exibindo "Confirmada — o credito ja foi aplicado na conta de destino" |
| `extra-auditoria/` | `funcionalidade-adicional-auditoria.png` | `auditor.py` capturando `agencia.1.creditar` e `agencia.0.confirmacao` |
| `extra-saldo-baixo/` | `funcionalidade-adicional-saldo-baixo.png` | Dashboard com o aviso de saldo baixo (R$ 40,00, abaixo do limite de R$ 50,00) |

## Sprint 3

### Parte A - Eleição de líder / Bully (secao 5.5)

**1. Por que o algoritmo de Bully sempre elege o processo de maior ID, e não o de menor? O resultado seria diferente (mas ainda assim correto) se a regra fosse invertida?**

A escolha de "maior ID" em si é arbitrária do ponto de vista da corretude - o que importa de verdade é que **todas as agências concordem com a mesma regra de desempate**, qualquer que ela seja, porque isso é o que garante que o algoritmo converge para um resultado único mesmo quando várias agências decidem eleger ao mesmo tempo (sem coordenação prévia). Se a regra fosse "menor ID entre os ativos", o algoritmo seria igualmente correto - só mudaria QUEM ganha em cada situação (ex.: na minha demonstração, a agência 2 venceu a eleição inicial porque tinha o maior ID entre {0,1,2}; com a regra invertida, a agência 0 teria vencido). A vantagem prática de "maior ID" sobre "menor ID" é só estilística/convencional (o ID mais alto costuma ser o "mais recente" num sistema que cresce adicionando processos com IDs crescentes) - não há vantagem alguma em termos de corretude, disponibilidade ou desempenho entre as duas regras.

**2. Você deve ter visto mais de uma agência declarar `TORNOU_LIDER` durante a subida, antes de convergir. Isso é um bug, ou um comportamento esperado do algoritmo?**

É comportamento esperado - reproduzi exatamente isso numa demonstração real (3 processos Python subindo ao mesmo tempo, sem RabbitMQ, só com o router do Bully). O histórico reconstruído por `historico_lideranca.py` mostrou a agência 2 declarando `TORNOU_LIDER` **três vezes** em menos de 1,4 segundo, antes de estabilizar:

```
(15:02:24.123) [agencia-2] TORNOU_LIDER {'id_agencia': 2}
(15:02:24.888) [agencia-2] TORNOU_LIDER {'id_agencia': 2}
(15:02:25.512) [agencia-2] TORNOU_LIDER {'id_agencia': 2}
```

Isso acontece porque, ao subir, as 3 agências disparam `iniciar_eleicao()` quase ao mesmo tempo, sem saber o que as outras estão fazendo. A agência 2 (a de maior ID) não tem ninguém acima dela para perguntar - então, toda vez que ela inicia uma eleição (seja na subida, seja porque recebeu uma `ELEICAO_RECEBIDA` de uma agência de ID menor e decidiu "também sou candidata"), ela se torna líder de novo, de forma redundante mas sempre com o mesmo resultado. Não é um bug porque o resultado final é sempre correto (a agência de maior ID entre as ativas vence) - é só o preço de um protocolo sem coordenação central: múltiplas "ondas" de eleição podem se sobrepor antes do sistema estabilizar, e cada onda recalcula o mesmo vencedor.

**3. O endpoint `/bully/eleicao` não tem nenhuma autenticação. Isso é um problema de segurança real para este projeto?**

Para o escopo deste projeto (ambiente de desenvolvimento/demonstração em sala, sem exposição à internet), não é um problema prático - é uma decisão deliberada de fidelidade ao roteiro (o código de referência também não autentica essas rotas), e o próprio sistema já tolera "ruído" de eleições espúrias (pergunta 2 acima mostra isso: múltiplas eleições concorrentes não quebram a corretude). Mas, em termos absolutos, é sim uma superfície de ataque real: qualquer processo que descubra a URL de uma agência pode (a) disparar eleições repetidamente, criando uma negação de serviço leve (cada eleição gera chamadas HTTP e escritas no log), ou (b) mais grave, enviar um `POST /bully/coordenador` falso anunciando uma agência inexistente ou maliciosa como líder - hoje isso seria aceito sem verificação nenhuma, já que `receber_coordenador` só confia no `id_agencia` do corpo da requisição. Como a líder ainda é só informativa nesta sprint (não coordena nenhuma operação bancária), o impacto real hoje é baixo; isso deixaria de ser verdade a partir do Sprint 4, quando a líder passa a coordenar transações distribuídas - nesse ponto, a mesma proteção já usada em `/interno/*` (segredo compartilhado via `X-Internal-Secret`) seria o mínimo razoável.

### Parte B - Heartbeat e failover automático (secao 6.4)

**1. O que aconteceria se o intervalo do heartbeat fosse muito curto (100ms) ou muito longo (60s)?**

Com 100ms, o heartbeat detectaria uma queda quase instantaneamente, mas pagaria um custo real de rede: com 3 agências, cada uma faz até 1 chamada HTTP a cada 100ms só para verificar a líder - 30 requisições por segundo de puro "estou vivo?", competindo por banda e CPU com o tráfego bancário de verdade, e criando falsos positivos de falha sob qualquer lentidão momentânea da rede (ver pergunta 3). Com 60s, o sistema ficaria até 1 minuto inteiro acreditando numa líder morta antes de reagir - inofensivo nesta sprint (a líder só é informativa), mas inaceitável a partir do Sprint 4, quando operações bancárias dependeriam de coordenação pela líder: um minuto de "líder fantasma" significaria um minuto de transações coordenadas potencialmente travadas ou perdidas. O valor padrão escolhido (3s) é um meio-termo razoável para o escopo de demonstração deste projeto - rápido o suficiente para um failover perceptível em segundos, sem gerar tráfego excessivo.

**2. A agência derrubada e subida de novo pode "tomar" a liderança de volta. Isso é desejável? Que problema prático isso pode causar?**

Não é desejável num sistema de produção, e é exatamente o comportamento que observei na minha demonstração: depois que matei a agência 2 (líder original) e a agência 1 assumiu corretamente (`TORNOU_LIDER {id_agencia: 1}`), se a agência 2 voltasse ao ar ela dispararia sua própria eleição ao subir e, como tem o ID mais alto, tomaria a liderança de volta - mesmo que a agência 1 estivesse coordenando algo nesse exato momento. Isso é uma característica inerente do Bully puro (a regra de desempate por ID é fixa e não leva em conta "há quanto tempo" ou "quão estável" é a liderança atual) e, no Sprint 4, seria um problema prático real: uma troca de liderança no meio de uma transação distribuída coordenada (2PC) poderia deixar a transação sem coordenador a meio caminho, ou pior, com dois coordenadores acreditando ser donos da mesma transação por um instante. Algoritmos de consenso mais robustos (Raft, por exemplo) resolvem isso com conceitos como "termo" (term) e exigindo que uma nova eleição só aconteça se a maioria concordar que a líder atual realmente caiu, em vez de qualquer processo de ID alto poder reassumir por decreto ao simplesmente voltar ao ar.

**3. O `TIMEOUT_MS`/`BULLY_TIMEOUT_HTTP` de 1 segundo é usado tanto para detectar uma agência fora do ar quanto para decidir se alguém respondeu a uma eleição. O que aconteceria se a rede estivesse genuinamente lenta?**

Encontrei exatamente esse efeito colateral na minha demonstração - não por lentidão de rede real, mas por uma variação do mesmo problema: uma leitura "desatualizada" (stale read) do estado da líder durante uma chamada bloqueante. A sequência real observada foi:

```
(15:02:31.710) [agencia-0] LIDER_ANUNCIADO {'lider': 1, 'agencia': 0}      # agencia 0 ja sabe: lider = 1
(15:02:33.153) [agencia-0] LIDER_NAO_RESPONDEU {'lider_atual': 2, ...}     # mas registra falha do lider = 2 (!)
(15:02:33.154) [agencia-0] ELEICAO_INICIADA {'id_agencia': 0}
```

O que aconteceu: o `verificar_heartbeat()` da agência 0 leu `lider_atual = 2` (o valor antigo) e, em seguida, ficou bloqueado por ~1s fazendo `GET /bully/lider` na agência 2 (já morta, aguardando o timeout). Enquanto essa chamada estava pendurada, chegou o `POST /bully/coordenador` anunciando a agência 1 como nova líder, atualizando corretamente o estado interno. Mas quando o `GET` finalmente expirou, o código original (fiel ao `verificarLider` do roteiro) simplesmente zera `liderAtual` e reinicia uma eleição - sobrescrevendo a informação correta que tinha chegado nesse meio-tempo, com base numa leitura que já estava desatualizada antes mesmo da chamada de rede terminar. O sistema se autocorrigiu no ciclo de heartbeat seguinte (a agência 1 foi reeleita líder dois segundos depois), mas o episódio mostra que, numa rede genuinamente lenta (não só uma agência morta), esse mesmo timeout de 1s causaria reeleições espúrias repetidas - o heartbeat ficaria "perseguindo" informação desatualizada em vez de simplesmente esperar a resposta demorada. Essa é uma limitação real do desenho simples do roteiro (o mesmo existe no código de referência Node.js), e uma correção razoável seria o `verificar_heartbeat` reler o estado logo antes de decidir reiniciar a eleição, abortando se a líder já tiver sido atualizada por outra via enquanto a chamada estava pendente.

### Parte C - Observando a eleição (secao 7.3)

**Quantas vezes a liderança mudou de mãos, e isso tem algum custo real?**

Na minha demonstração ao vivo, contando os eventos `TORNOU_LIDER` no histórico reconstruído por `historico_lideranca.py`: a agência 2 declarou-se líder **3 vezes** durante a tempestade de eleições da subida inicial (entre 24.123s e 25.512s, um intervalo de ~1,4s), e depois do failover a agência 1 declarou-se líder **2 vezes** (uma às 31.020s e outra às 35.503s, por causa exatamente da leitura desatualizada descrita na pergunta 3 da Parte B). Em nenhum dos dois casos a liderança mudou de mãos **de fato** entre agências diferentes mais vezes que o necessário - são a mesma agência reafirmando o mesmo resultado. Ainda assim, isso tem um custo real, mesmo não afetando o resultado final: cada `TORNOU_LIDER` redundante dispara uma rodada completa de `POST /bully/coordenador` para as outras agências (2 chamadas HTTP cada vez), e cada `ELEICAO_INICIADA`/`ELEICAO_RECEBIDA` grava uma linha no log JSONL e imprime no console. Com 3 agências isso é desprezível; em um sistema real com dezenas ou centenas de processos, essa "tempestade" na subida (ou depois de qualquer rede instável) poderia gerar um pico de tráfego e I/O proporcional a O(N²) mensagens, mesmo quando o resultado final já era previsível desde o primeiro round.

### Parte D - App Flutter (secao 8.3)

**1. Com que frequência o app consulta `/bully/lider`, e que trade-off foi considerado?**

O `LiderProvider` consulta a cada 5 segundos (`Timer.periodic`). O trade-off é o mesmo da Parte B, só do lado do cliente: um intervalo curto detecta a troca de líder mais rápido na tela, mas consome mais bateria e dados do celular (3 requisições HTTP por ciclo, já que o app também atualiza agências-ativas e histórico); um intervalo longo economiza recursos, mas deixa o painel mostrando uma líder desatualizada por mais tempo após um failover real. 5 segundos foi escolhido como um meio-termo visível numa demonstração em sala (o heartbeat do backend já reage em ~3s, então o app não precisa ser mais rápido que o próprio mecanismo que está observando) sem gerar polling agressivo.

**2. Se o app consultasse duas agências diferentes e elas respondessem líderes diferentes, como ele se comporta?**

O `LiderProvider._consultarLiderComFallback()` tenta as agências **em ordem** (0, 1, 2) e usa a resposta da **primeira que responder** - ele não consulta as três e compara; o fallback existe só para o caso de a primeira estar fora do ar, não para desempatar respostas conflitantes. Isso significa que, durante uma transição (uma agência já sabe da nova líder, outra ainda não), o app pode mostrar uma informação momentaneamente desatualizada - exatamente o mesmo tipo de inconsistência transitória que observei entre as próprias agências na Parte B (pergunta 3). Isso é um problema real, mas só **transitório**: como o app consulta de novo a cada 5s, a próxima consulta tende a pegar uma agência já atualizada (a convergência do próprio Bully normalmente acontece em menos de 1 segundo), então o painel se autocorrige sozinho na consulta seguinte, sem exigir nenhuma lógica de desempate no app.

**3. Comparando a arquitetura do app Flutter com o frontend web: o que foi reaproveitável, e o que precisou ser pensado diferente?**

Reaproveitável (conceitos, não código): a própria API REST e o contrato de erro (`{"erro": "..."}`), o modelo de sessão (token JWT + id da conta, persistido localmente) e a separação entre "camada de API" (`ApiClient`/`*Service` no Flutter, equivalente a `api/client.js`) e "camada de estado" (`Provider`/`ChangeNotifier`, equivalente ao `AuthContext.jsx` + estado local dos componentes React). Precisou ser pensado diferente: no web, "estado local" quase sempre significa reconsultar o servidor quando a página recarrega - não há uma noção forte de "funcionar sem rede". No mobile, a expectativa de app instalado é ficar usável mesmo offline, o que exigiu uma camada inteira que não existe no frontend web (armazenamento local persistente com Hive, fila de operações pendentes, detecção de conectividade) - o offline-first não é um detalhe de implementação, é uma camada arquitetural adicional que o web nunca precisou ter.

### Parte E - Sincronização offline-first (secao 9.6)

**1. Por que comparar o vetor inteiro, e não só o saldo?**

Porque o vetor detecta **qualquer** mudança causal na agência desde a última leitura do app, enquanto comparar só o saldo só detectaria mudanças que, por coincidência, alteraram o saldo da MESMA conta para um valor diferente - e pior, pode gerar falsos negativos perigosos: se a conta recebeu um depósito de R$ 50 e depois um saque de R$ 50 enquanto o app estava offline, o saldo volta exatamente ao mesmo valor que o app tinha guardado, mas duas operações reais aconteceram no meio do caminho. Uma comparação de saldo diria "nada mudou, pode aplicar direto"; a comparação de vetor (que avança a cada evento, independente do efeito final no saldo) detecta corretamente que o estado mudou, mesmo quando o valor numérico coincide.

**2. Qualquer mudança no vetor da agência (mesmo de outra conta) é tratada como conflito. Por que essa simplificação existe, e o que seria necessário para ser mais preciso por conta?**

Essa simplificação existe porque o relógio vetorial implementado é **por agência**, não por conta - há um único vetor (`RelogioVetorial`) compartilhado por todas as contas que vivem naquela agência, porque ele também precisa capturar a ordem causal de eventos entre agências diferentes (transferências, eleições de líder), não só operações dentro de uma conta. Isso significa que um depósito na conta 3 incrementa o mesmo contador que um saque na conta 7, se as duas contas pertencerem à mesma agência - então, do ponto de vista da conta 7, uma mudança completamente alheia (na conta 3) já torna seu `vetor_conhecido` "desatualizado" em relação ao vetor atual da agência, mesmo que nada tenha mudado NA conta 7 especificamente. Para tornar a detecção precisa por conta, seria necessário guardar, junto com cada conta, o valor do vetor (ou um contador derivado dele) no momento da última operação APLICADA àquela conta especificamente - e comparar o `vetor_conhecido` do app não contra o vetor global da agência, mas contra esse "vetor da última modificação da conta X". Isso exigiria uma estrutura adicional por conta (ex.: `Conta.vetor_ultima_modificacao`), atualizada em cada operação que afeta aquela conta, em vez de reaproveitar diretamente `relogio.obter_vetor_atual()`.

**3. O que o app deveria fazer quando a sincronização é recusada (409) - descartar, tentar de novo automaticamente, ou perguntar à pessoa usuária?**

Decidi **descartar a operação e avisar visivelmente**, sem tentar de novo automaticamente nem exigir uma decisão interativa da pessoa usuária no momento (ver `FilaPendenteProvider._registrarConflito`). Justificativa: tentar de novo automaticamente com o MESMO valor seria perigoso num app bancário - o app não tem como saber se a mudança que causou o conflito tornaria a operação original ainda válida (ex.: um saque que agora excederia o saldo) ou se aplicá-la de novo seria uma duplicação indesejada; forçar uma decisão interativa bloqueante (um diálogo modal exigindo resposta imediata) seria ruim de experiência justamente no cenário em que isso tende a acontecer (o app acabou de reconectar, possivelmente em segundo plano). Descartar com aviso visível é a opção mais segura: nenhum dinheiro é movido com base numa informação desatualizada, a pessoa usuária fica sabendo exatamente o que aconteceu e qual é o saldo real, e pode decidir repetir a operação manualmente (com dados atualizados) se ainda fizer sentido.

### Parte F - App Flutter - offline-first (secao 10.3)

**1. Qual biblioteca de armazenamento local, e por quê? Quais alternativas?**

Hive (`hive` + `hive_flutter`). Considerei as três opções citadas no roteiro: `sqflite` (SQLite relacional, exigiria escrever SQL manual para um caso de uso que não tem relações complexas entre tabelas - é só "a última leitura de cada conta" e "uma lista de operações pendentes") e `Drift` (mais robusto e type-safe, mas depende de `build_runner`/geração de código, o que seria arriscado implementar sem poder validar a geração num ambiente com o Flutter SDK completo). O Hive resolveu os dois casos de uso do app (cache chave-valor por conta, fila de pendentes) guardando `Map`s simples, sem exigir nenhum `TypeAdapter` gerado - uma decisão deliberada para não depender de code generation.

**2. O que aconteceu na tela quando a sincronização foi recusada?**

O comportamento implementado (`FilaPendenteProvider` + `HomeScreen`): a operação pendente é removida da fila local (o "selo" de pendência desaparece), o saldo em cache é atualizado para o valor REAL devolvido pelo backend no corpo do 409 (`conta_atual`), e uma mensagem persistente aparece na tela principal ("Depósito de R$ X,XX não pôde ser sincronizado: o saldo da conta mudou enquanto o app estava offline"), que só desaparece quando a pessoa usuária toca em "Ok, entendi" - não é um toast que passa sozinho, nem um erro escondido no console. Escolhi essa abordagem (visível e persistente, mas não bloqueante) em vez de um diálogo modal porque o conflito pode acontecer em segundo plano (o app sincronizando sozinho ao reconectar, sem ninguém olhando a tela nesse instante) - um modal exigiria uma pessoa presente para ser dispensado; um banner persistente é visto na próxima vez que o app for aberto, sem interromper nada.

**3. Que risco a UI otimista traz num app bancário, e como o design reduz esse risco?**

O risco central é mostrar um saldo que ainda não é real como se fosse definitivo - numa aplicação bancária, isso pode levar a pessoa usuária a tomar decisões financeiras (ex.: gastar o "saldo" de um depósito que na verdade ainda não foi confirmado pela agência, e que pode vir a ser rejeitado por conflito). O design reduz esse risco de três formas: (1) o saldo otimista (`ContaProvider.saldoExibido`) é sempre calculado a partir do último saldo OFICIAL confirmado mais o efeito líquido das operações pendentes - nunca substitui silenciosamente o dado real; (2) toda vez que há pelo menos uma operação pendente, um selo visível ("N operação(ões) pendente(s) de sincronização") fica na tela, deixando claro que aquele número ainda não é definitivo; (3) se a sincronização falhar, o saldo é corrigido imediatamente para o valor real devolvido pela agência, com aviso explícito - o otimismo nunca fica "pendurado" silenciosamente, ele é sempre resolvido (confirmado ou corrigido) na primeira oportunidade de conexão.

### Funcionalidade adicional (Sprint 3)

#### 1. Eleição sob demanda

**O que faz:** um botão no painel de liderança do app ("Forçar nova eleição") e um endpoint correspondente (`POST /bully/eleicao/forcar`) disparam uma nova rodada de eleição manualmente, sem precisar derrubar nenhuma agência - útil para demonstração em sala, exatamente como sugerido no roteiro.

**Como foi implementada:** a rota chama `bully.iniciar_eleicao()` numa thread separada e responde imediatamente (`{"mensagem": "Nova eleição disparada."}`), já que a eleição em si pode levar até alguns segundos (depende de quantas agências não respondem a tempo); o app espera 1s e depois atualiza o painel inteiro (líder, agências ativas, histórico).

**Por que essa escolha:** é a forma mais direta de demonstrar o algoritmo funcionando sem depender de matar processos ao vivo durante uma apresentação, reduzindo o risco de algo não convergir a tempo na hora da demonstração.

**Evidência:** `evidencias/sprint3/extra-eleicao-sob-demanda/`.

#### 2. Indicador de agências ativas

**O que faz:** o painel de liderança mostra não só quem é a líder, mas o status (ativa/fora do ar) de cada uma das 3 agências, com um indicador visual (ponto verde/vermelho) por agência.

**Como foi implementada:** `GET /bully/agencias-ativas` faz um ping síncrono (`GET /bully/lider`, com o mesmo timeout do heartbeat) em cada agência conhecida e devolve `{id, url, ativa}` para cada uma - calculado sob demanda na própria chamada, não depende do heartbeat já ter rodado antes.

**Por que essa escolha:** sem isso, uma pessoa olhando só "líder = agência 1" não sabe se as outras duas estão realmente ativas (só não são líderes) ou se estão fora do ar - o indicador torna visível, direto na tela, a mesma informação que hoje só aparece implicitamente nos logs do backend.

**Evidência:** `evidencias/sprint3/extra-agencias-ativas/`.

#### 3. Histórico de líderes na tela

**O que faz:** além da líder atual, o painel do app mostra uma lista das trocas de liderança mais recentes (cada vez que alguma agência se tornou líder, com o horário).

**Como foi implementada:** `GET /bully/historico` reaproveita a mesma lógica de domínio (`app/services/historico_lideranca.py`) usada pelo script standalone `historico_lideranca.py` da Parte C - sem duplicar a lógica de leitura/filtro dos logs `.jsonl` -, devolvendo só a sub-lista de eventos `TORNOU_LIDER` (`linha_do_tempo_lideres`) para o app renderizar.

**Por que essa escolha:** transforma uma informação que, até a Parte C, só existia como saída de um script de linha de comando, em algo visível para qualquer pessoa usando o app - sem precisar rodar nada no terminal durante uma demonstração.

**Evidência:** `evidencias/sprint3/extra-historico-lideres/`.

### Evidências do Sprint 3 (índice)

Todas as evidências abaixo (Partes A-F e os 3 extras) foram capturadas nesta sessão a partir de execuções reais - as de backend (A-C, E) via chamadas HTTP reais (Swagger UI ou `curl`/PowerShell) contra as 3 agências rodando de verdade com RabbitMQ real (CloudAMQP); as do app (D, F) via um emulador Android real (`Pixel_7`, API 36) controlado por `adb`, com login JWT de verdade e dados reais do backend. Nenhuma é montagem ou simulação - todas as telas/respostas mostram o estado real do sistema no momento da captura.

| Pasta | Arquivo | O que mostra |
|---|---|---|
| `parte-a-bully/` | `eleicao-inicial.png` | As 3 agências convergindo para a mesma líder (`GET /bully/lider` nas 3, via Swagger) |
| `parte-b-heartbeat/` | `failover.png` | A líder (agência 2) derrubada de verdade e a nova eleição automática elegendo a agência 1 |
| `parte-c-historico-lideranca/` | `historico-lideranca.png` | Saída real de `python historico_lideranca.py` (eventos desta sessão + a linha do tempo completa de líderes) |
| `parte-d-app-flutter/` | `app-lider-atual.png` | App Flutter (emulador real) mostrando a líder atual, as 3 agências ativas e o histórico de líderes |
| `parte-d-app-flutter/` | `app-failover.png` | Antes/depois lado a lado: o mesmo app, sem ser tocado, atualizando sozinho de "Agência 2" para "Agência 1" após eu matar o processo da líder |
| `parte-e-sincronizacao/` | `conflito-sincronizacao.png` | Backend recusando (409) uma sincronização com vetor desatualizado, reproduzido via requisições reais |
| `parte-f-offline-first/` | `app-offline.png` | App em modo avião real (`adb shell svc wifi/data disable`), depósito pendente com saldo otimista e selo visível |
| `parte-f-offline-first/` | `app-sincronizacao.png` | App reconectado, sincronizando a pendência sozinho (saldo bate com o valor real do backend, selo removido) |
| `parte-f-offline-first/` | `app-conflito-via-app-bonus.png` | Bônus: um conflito 409 genuíno reproduzido pelo próprio app (não forçado manualmente) - ver nota de transparência acima |
| `extra-eleicao-sob-demanda/` | `eleicao-forcada.png` | Botão "Forçar nova eleição" no app + nova entrada real no histórico de líderes |
| `extra-agencias-ativas/` | `agencias-ativas.png` | Indicador de agências ativas/fora do ar no painel (agência 1 derrubada de propósito para a foto) |
| `extra-historico-lideres/` | `historico-lideres.png` | Lista de trocas de liderança na tela do app, com várias entradas reais |

Falta apenas o vídeo de apresentação (`evidencias/sprint3/apresentacao-sprint3.mp4`), a ser gravado pela pessoa estudante seguindo `evidencias/sprint3/ROTEIRO_VIDEO_SPRINT3.md`.

## Sprint 4

> **Nota de transparência (uso de IA):** o código do Sprint 4 (persistência durável, 2PC, Docker, LocalStack) foi escrito com apoio do Claude (Anthropic). As Partes A, B e C (persistência, participante e coordenador do 2PC) foram **validadas de ponta a ponta nesta sessão**, rodando as 3 agências como processos Python reais e separados (`python -m app.main`, não em containers, já que este ambiente não tinha Docker disponível), com chamadas HTTP reais entre elas (incluindo o segredo interno real) e falhas injetadas de verdade (`os._exit(1)` em `app/services/falhas.py`) - não é uma simulação de código, os testes abaixo mostram saldos e logs reais produzidos por essa execução. O que **não** foi validado nesta sessão, e fica como pendência explícita (ver `GUIA_PENDENCIAS_SPRINT4.md`): o build e o `docker compose up` de verdade (só a sintaxe foi revisada), e a Parte F contra um LocalStack real (o código do SNS/Lambda/S3/DynamoDB foi escrito seguindo a API documentada da AWS, mas nunca executado contra o emulador real nem contra a AWS).

### Parte A - Persistência, containers e rotas internas protegidas (seção 5.10)

**1. Por que gravar em um arquivo temporário e depois renomear, em vez de sobrescrever o arquivo definitivo diretamente? O que poderia ficar no disco se a agência caísse no meio de uma escrita direta?**

Porque escrever por cima do arquivo definitivo não é uma operação atômica: o sistema operacional grava os bytes aos poucos, e se o processo morrer (ou a máquina perder energia) no meio dessa escrita, o arquivo fica com parte do conteúdo antigo e parte do novo - na prática, quase sempre um JSON inválido (corrompido), porque a escrita foi truncada num ponto qualquer do texto. Na próxima subida, `EstadoDuravel.carregar()` (`agencia/app/services/armazenamento.py`) tentaria `json.loads` nesse arquivo e lançaria uma exceção, e a agência não conseguiria nem iniciar - perderíamos não só a mudança que estava sendo gravada, mas todo o estado anterior que estava intacto antes da escrita começar. Escrever no `.tmp`, forçar `os.fsync` (garante que os bytes saíram do buffer do processo e chegaram ao disco) e só então `os.replace` (que o POSIX e o NTFS garantem ser atômico dentro do mesmo sistema de arquivos) elimina essa janela: o arquivo definitivo ou tem o conteúdo antigo completo, ou tem o novo completo - nunca uma mistura.

**2. Sem o volume, o que aconteceria com as contas ao recriar os containers? E se um participante perdesse o disco no meio de uma transação 2PC?**

Sem o volume, `/dados` dentro do container é parte do filesystem efêmero da própria imagem/container: ao remover o container (`docker compose down` seguido de `up`, que recria os containers do zero), esse diretório desaparece junto, e a agência sobe com `EstadoDuravel.carregar()` não encontrando `estado-agencia-N.json` - ou seja, todas as contas, saldos e o histórico de transações 2PC voltam a zero, como se a agência nunca tivesse processado nada. No meio de uma transação 2PC, se um participante perdesse o disco depois de ter votado SIM (e portanto depois de ter gravado a reserva em `self._estado.participacoes`), ele "esqueceria" tanto a própria promessa quanto a reserva do dinheiro: ao reiniciar, a conta volta a ter `reservado = 0` mesmo que, do ponto de vista do coordenador, aquela transação ainda esteja com aquele participante como tendo votado SIM. Se o coordenador decidir COMMIT depois disso e reentregar a decisão, o participante (sem registro da participação) cairia no ramo `if not minhas: ... return {"erro": ...}` de `Participante.decidir` - a transação ficaria presa sem nunca ser aplicada, ou, pior, se o participante tivesse perdido só a reserva mas já tivesse outras operações concorrentes usando aquele saldo "livre" incorretamente, haveria overdraft. É exatamente por isso que o volume não é opcional para o 2PC: sem ele, a promessa que sustenta o protocolo simplesmente não existe depois de uma queda.

**3. O relógio vetorial não é persistido - isso pode violar a causalidade registrada nos logs? Descreva um cenário e proponha uma correção.**

Sim. Cenário: a agência 0 está no vetor `[12, 5, 8]` e registra um evento `TRANSFERENCIA_DEBITO` com esse vetor. A agência cai e reinicia; `RelogioVetorial.__init__` recria o vetor do zero, `[0, 0, 0]`. O próximo evento local vira `[1, 0, 0]`. Comparando esse novo evento com o antigo (`[12, 5, 8]`) pela regra de `comparar_vetores`, nenhum domina o outro em todas as posições (nem `[1,0,0] <= [12,5,8]` é verdade para a posição 0 antiga... na verdade aqui `[1,0,0] <= [12,5,8]` *é* verdade posição a posição - o problema real é mais sutil e mais grave: um evento genuinamente **depois** do reinício pode ter um vetor **menor ou igual**, posição a posição, a um evento que aconteceu **antes** do reinício, fazendo `comparar_vetores` classificá-los como `ANTES` quando na verdade a ordem real é a oposta. Isso quebra a garantia central do relógio vetorial (detectar causalidade corretamente) logo depois de qualquer reinício, contaminando justamente a lógica de detecção de conflito do Sprint 3 (`/contas/{id}/sincronizar`) e o próprio protocolo 2PC, que depende de `ao_enviar`/`ao_receber` para ordenar `2PC_PREPARAR_ENVIADO` e companhia nos logs. Correção simples: persistir o vetor dentro do mesmo arquivo atômico do `EstadoDuravel` (um campo `vetor` ao lado de `contas`/`coordenacoes`/`participacoes`) e, no `RelogioVetorial.__init__`, aceitar um vetor inicial em vez de sempre `[0] * numero_agencias` - restaurando de onde parou, em vez de do zero.

**4. O token interno é um segredo único e compartilhado - quais são os limites dessa proteção? O que seria mais robusto?**

O segredo é o mesmo para as 3 agências e para todas as rotas internas: qualquer agência (ou qualquer pessoa que descubra o valor de `ICEI_INTERNAL_SECRET`, por exemplo lendo uma variável de ambiente exposta por engano, um log, ou interceptando tráfego não criptografado) pode chamar `/2pc/preparar`, `/2pc/decidir`, `/bully/eleicao` e `/bully/coordenador` de **qualquer** agência, se passando por qualquer outra - não há como uma agência provar *qual* agência ela é, só que ela "conhece o segredo". Isso significa, por exemplo, que um atacante com o segredo poderia forjar uma decisão `COMMIT` para uma transação que nunca passou pela fase de votação, ou anunciar-se como líder Bully sem nunca ter vencido uma eleição. Mais robusto seria: (a) TLS mútuo (mTLS), em que cada agência tem seu próprio certificado e as outras verificam a identidade do certificado, não um segredo compartilhado; (b) uma rede privada (ex.: uma rede Docker/VPC isolada, sem a porta exposta ao host) para que as rotas internas nem sejam alcançáveis de fora da infraestrutura das agências; (c) um segredo por par de agências (ou um token assinado, tipo JWT de serviço, com `iss`/`aud` identificando quem é o chamador) em vez de um segredo único global.

### Parte B - O participante do 2PC (seção 6.6)

**1. Por que gravar a promessa em disco antes de responder SIM?**

Porque o voto SIM *é* a promessa "eu garanto que aplico essa operação quando você mandar", e essa garantia só é real se ela sobrevive a uma queda. Se o participante respondesse SIM primeiro e gravasse depois, existe uma janela entre a resposta HTTP sair e a gravação em disco acontecer: se a agência cair exatamente nessa janela, o coordenador acredita (recebeu `voto: "SIM"`) que o participante se comprometeu, mas ao reiniciar o participante não tem absolutamente nenhum registro daquela transação (nem em `participacoes`, nem a reserva em `conta.reservado`). Se o coordenador depois decidir COMMIT e entregar a decisão, ela cairia no ramo "transação desconhecida" do participante (`Participante.decidir`, `if not minhas`) - o COMMIT nunca seria aplicado, apesar do coordenador achar que a transação foi concluída com sucesso. Gravar antes elimina essa janela: se a agência cai antes de gravar, o coordenador conta aquilo como timeout (voto NAO, é seguro); se cai depois de gravar mas antes de responder, a promessa já existe em disco e o participante, ao reiniciar, consegue descobrir a decisão real consultando o coordenador (`resolver_em_duvida`) - o protocolo nunca perde uma promessa que o coordenador acredita existir.

**2. O que significa a operação ser idempotente aqui? Por que a rede torna isso obrigatório, e não opcional?**

Significa que chamar `preparar` ou `decidir` duas vezes (ou mais) com os mesmos parâmetros produz exatamente o mesmo resultado e o mesmo efeito colateral da primeira chamada - nunca reserva o dinheiro duas vezes, nunca debita/credita duas vezes. Isso é obrigatório, não opcional, porque a rede não garante exactly-once: um timeout no lado do coordenador pode ser causado por uma resposta que se perdeu na volta (a operação no participante já aconteceu, só a confirmação que não chegou), levando o coordenador a reenviar a mesma pergunta/decisão (ver `Coordenador.reentregar_pendentes` e a lógica de retry) - sem idempotência, um "reenvio de segurança" se tornaria uma duplicação real de dinheiro. No código, a idempotência vem da chave `"{tx_id}:{tipo}"` em `participacoes`: se já existe uma entrada para essa chave, `preparar` devolve o voto já registrado em vez de reavaliar/reservar de novo; e `decidir` só aplica a operação se `participacao["estado"] == "PREPARADO"` (ou seja, ainda não foi commitada/abortada antes).

**3. Por que o participante, depois de votar SIM, não pode decidir sozinho abortar por timeout?**

Porque o voto SIM é uma promessa para com o **coordenador**, não uma opinião revisável: no momento em que o participante respondeu SIM, ele perdeu o direito de decidir o resultado daquela transação unilateralmente - só o coordenador sabe se *todos* os outros participantes também votaram SIM (informação que o participante individual não tem). Se o participante decidisse abortar por conta própria após um tempo sem notícia do coordenador, e o coordenador - por algum motivo (ex.: estava processando os outros votos, ou a rede estava lenta, não necessariamente caído) - decidisse COMMIT, o sistema teria dois "fatos" incompatíveis sobre a mesma transação: um participante aplicou ABORT, outro aplicou COMMIT, violando a garantia central do 2PC (todos os participantes concordam na mesma decisão). Por isso o participante só pode ficar "em dúvida" e perguntar (`resolver_em_duvida`), nunca decidir por conta própria - esse é também a raiz do bloqueio do 2PC discutido na Parte D.

**4. Por que o débito reserva o valor em vez de debitar direto na fase 1?**

Porque na fase 1 ainda não se sabe se a transação vai ser commitada ou abortada - debitar de verdade seria assumir o resultado antes de ele existir, e teria que ser desfeito (com um estorno) em caso de ABORT, o que é mais uma operação sujeita a falhas e menos natural que simplesmente nunca ter debitado. A reserva resolve um problema mais sutil: sem ela, duas transferências simultâneas da mesma conta (ex.: duas transferências de R$ 600 cada, saindo de uma conta com saldo de R$ 1000, cada uma delas verificando `saldo >= valor` na hora de votar) poderiam ambas ver saldo suficiente (R$ 1000 >= R$ 600, nas duas, se a verificação acontecer antes de qualquer debitar) e ambas votarem SIM - um "double spend" de fato, com o saldo real terminando negativo quando as duas comitarem. Ao reservar o valor na fase 1 (`conta.reservado += valor`) e checar `saldo_disponivel()` (saldo menos o já reservado) em vez de `saldo` bruto, a segunda transferência concorrente veria `saldo_disponivel = 1000 - 600 = 400 < 600` e votaria NAO corretamente - a reserva fecha a janela de corrida entre a votação e a decisão final sem precisar debitar (e arriscar ter que desfazer) nada ainda.

### Parte C - O coordenador, a recuperação e a nova `transferir` (seção 7.4)

**1. Por que gravar a decisão antes de comunicá-la? O que aconteceria se a ordem fosse inversa?**

Porque a decisão gravada em disco é o "ponto sem volta" do protocolo - depois que ela existe, o coordenador sabe, com certeza, para onde a transação vai, mesmo que caia no segundo seguinte. Se a ordem fosse inversa (comunicar primeiro, gravar depois), existiria uma janela em que o coordenador já mandou COMMIT para um ou mais participantes (que aplicaram a operação) mas ainda não tem esse fato registrado em disco; se o coordenador cair exatamente nessa janela, ele reinicia sem saber que decisão tomou para aquela transação - a lógica de recuperação (`Coordenador.recuperar`) só sabe presumir ABORT para transações que ficaram em `PREPARANDO`, e aplicaria esse aborto presumido mesmo que, na realidade, um participante já tenha commitado de verdade. Isso quebraria a garantia de que todos os participantes concordam: um teria aplicado COMMIT (porque recebeu a mensagem antes da queda) e os outros nunca saberiam que deveriam fazer o mesmo (o coordenador, ao se recuperar, nunca vai reentregar uma decisão que ele mesmo não acredita ter tomado).

**2. Por que o aborto presumido é seguro para transações em fase 1, mas não seria seguro presumir COMMIT?**

É seguro presumir ABORT para uma transação que ficou `PREPARANDO` porque, se o coordenador nunca chegou a gravar `coord["decisao"]` e `coord["estado"] = "DECIDIDA"`, isso significa (pela própria ordem do código em `Coordenador.coordenar` - decide e grava *antes* de entregar) que a decisão jamais foi tomada, e portanto jamais foi comunicada a ninguém - nenhum participante pode ter recebido COMMIT, porque o COMMIT nunca existiu. Abortar, nesse caso, apenas formaliza em disco um fato que já era verdade (a transação nunca de fato aconteceu). Presumir COMMIT seria perigosamente diferente: significaria aplicar uma operação (debitar/creditar de verdade) sem ter a garantia de que *todos* os participantes votaram SIM - a fase 1 pode ter sido interrompida com um NAO de algum participante, ou nem ter terminado de perguntar a todos. Presumir COMMIT poderia criar dinheiro do nada (creditar sem ter certeza de que o débito correspondente também vai ser aplicado) ou aplicar uma operação que o próprio coordenador nunca validou como segura.

**3. A mesma agência pode ser coordenadora e participante da mesma transação - isso causa algum problema? Como o código lida com isso?**

Não causa problema porque `Coordenador.coordenar` trata todos os participantes de forma uniforme: ele sempre chama `_pedir_voto`/`_entregar_decisao` via HTTP (`cliente_interno.post`), mesmo quando `participante["agencia"] == self.id_agencia` - ou seja, a agência líder faz uma chamada HTTP para si mesma (`http://localhost:400X/2pc/preparar`, ou `http://agencia-N:4000/...` em container). Isso foi verificado na prática nesta sessão: ao transferir entre as contas 0 e 1 com a agência 2 como líder, não houve nenhum tratamento especial - o fluxo é idêntico ao de participantes remotos. A uniformidade evita um bug sutil comum nesse tipo de protocolo (tratar o caso "sou eu mesma" como um atalho síncrono, que poderia pular a gravação da promessa em disco por "não precisar", e depois se revelar necessária se a agência cair entre decidir internamente e aplicar).

**4. Compare com o Sprint 2: que garantia o 2PC dá que a abordagem anterior não dava, e que custo ele introduz?**

O Sprint 2 debitava a origem e **depois** publicava a mensagem de crédito - entre essas duas etapas, se a agência de origem caísse ou a publicação falhasse de um jeito não detectado, o dinheiro saía de uma conta e nunca chegava a outra (exatamente a falha que este sprint resolve - comprovado nesta sessão: a transferência para uma conta inexistente agora aborta e devolve `disponivel: 900.0` idêntico ao saldo antes da tentativa, em vez de debitar e perder o valor). O 2PC garante atomicidade: ou as duas pontas (débito e crédito) acontecem, ou nenhuma acontece - nunca um meio-termo. O custo é real: (a) **latência** - uma transferência agora exige, no mínimo, duas rodadas de ida-e-volta HTTP por participante (preparar + decidir) antes de responder ao cliente, contra uma publicação assíncrona fire-and-forget do Sprint 2; (b) **disponibilidade** - se qualquer participante ou o próprio coordenador estiver fora do ar, a transação pode abortar (timeout) ou, pior, bloquear com o dinheiro reservado até o coordenador voltar (ver Parte D) - o Sprint 2 nunca bloqueava dinheiro, só atrasava a entrega da mensagem.

### Parte D - Testes de falha (seção 8.7)

> Os cenários abaixo foram executados **de verdade** nesta sessão, com as 3 agências como processos Python separados (não em Docker - ver nota de transparência no topo desta seção) e falha injetada via a variável `FALHA_2PC`. Pendências explícitas de reprodução via `docker compose` (prints obrigatórios da seção 4.2) estão em `GUIA_PENDENCIAS_SPRINT4.md`.

| Cenário | O que foi feito | Observado nos logs reais | Invariante |
| --- | --- | --- | --- |
| Commit normal | Transferência de R$ 100 da conta 0 (agência 0) para a conta 1 (agência 1), coordenada pela agência 2 (líder) | `2PC_VOTO_SIM` (0 e 1) → `2PC_DECISAO_COMMIT` (2) → `2PC_COMMIT_APLICADO` (0 e 1) → `2PC_CONCLUIDA` (2) | Saldo 0: 1000→900; saldo 1: 500→600. Soma preservada (1500). |
| Abort por saldo insuficiente | Transferência de R$ 99999 da conta 0 (saldo disponível 900) | Resposta `422`, `motivos: ["Saldo insuficiente."]` | Saldo da conta 0 permaneceu 900, `reservado: 0`. |
| Abort por conta inexistente | Transferência da conta 0 para a conta 99 (não existe em nenhuma agência) | Resposta `422`, `motivos: ["Conta não encontrada nesta agência."]` | Saldo da conta 0 inalterado - diferente do Sprint 2, o débito nunca ficou aplicado sem o crédito correspondente. |
| Cenário 2 - participante cai depois de votar (`participante-apos-votar`) | Agência 0 configurada com `FALHA_2PC=participante-apos-votar`; transferência da conta 0 (nela) para a conta 1 | Agência 0: `2PC_VOTO_SIM` → processo derrubado (`os._exit`) antes de responder ao coordenador. Agência 2 (coordenador): `2PC_VOTO_TIMEOUT` para a agência 0 → `2PC_DECISAO_ABORT` → decisão entregue à agência 1, que aplicou `2PC_ABORT_APLICADO` (liberou a reserva do crédito). Agência 0, ao ser reiniciada (simulando o `restart: on-failure` do Docker): `2PC_RESOLVIDA_POR_CONSULTA` (consultou a agência 2 e recebeu ABORT) → `2PC_ABORT_APLICADO` (liberou a própria reserva do débito) | Saldo final da conta 0: 850 (igual a antes da tentativa), `reservado: 0`. Nenhuma reserva presa em nenhuma das duas agências. |
| Cenário 3/5 - bloqueio do 2PC (coordenador fora do ar) | Implícito no cenário acima entre a queda da agência 0 e seu reinício: enquanto a agência 0 estava fora do ar, a agência 1 (que já tinha votado SIM e tinha R$ 100 reservados) ficaria "em dúvida" se o *coordenador* (não um participante) fosse quem tivesse caído nesse intervalo - o mecanismo é o mesmo `resolver_em_duvida`/`2PC_BLOQUEADA_AGUARDANDO_COORDENADOR` testado isoladamente nos testes automatizados (`tests/test_participante.py::test_resolver_em_duvida_avisa_bloqueio_quando_coordenador_nao_responde`) | `2PC_BLOQUEADA_AGUARDANDO_COORDENADOR` registrado quando a consulta ao coordenador falha | O dinheiro continua reservado (`reservado > 0`, `disponivel < saldo`) enquanto o coordenador não responde - reproduzido via Docker fica pendente (ver guia). |
| Cenário 4 - coordenador cai depois de decidir COMMIT | Não reproduzido nesta sessão com um coordenador real (o teste automatizado `test_coordenador.py` cobre a lógica de `recuperar()`/decisão durável isoladamente) | - | Pendência de reprodução via Docker (ver guia). |

**1. No cenário 2, o coordenador decidiu ABORT por timeout, mas o participante tinha votado SIM em disco - por que isso não gera inconsistência? Quem "vence"?**

Quem vence é sempre a decisão do **coordenador**, nunca o voto isolado de um participante - e isso não gera inconsistência porque o voto SIM, por si só, nunca aplicou nada: ele só reservou o dinheiro (`conta.reservado += valor`) e gravou a promessa, sem debitar/creditar de verdade. O coordenador, ao não receber a resposta a tempo, trata esse silêncio como se fosse um NAO (é a postura conservadora correta: ele não tem como distinguir "o participante votou NAO e a resposta chegou" de "o participante caiu e nunca respondeu" - nos dois casos, o seguro é abortar). Quando a agência 0 volta e descobre, consultando a agência 2 via `GET /2pc/status/{tx_id}`, que a decisão real foi ABORT, ela simplesmente libera a própria reserva (`Participante.decidir` com `decisao="ABORT"`) - o voto SIM "silenciosamente" se torna irrelevante, porque a decisão final sempre prevalece sobre o voto individual. O protocolo é desenhado justamente para que o voto de um participante nunca seja autoritativo por si só.

**2. O bloqueio do cenário 5 é uma falha de safety ou de liveness? Justifique.**

É uma falha de **liveness** (vivacidade), não de safety (segurança). Safety significa "nada de errado acontece" - e no bloqueio nada de errado acontece: o dinheiro não é perdido, não é duplicado, nenhum participante aplica uma operação sem ter certeza; o sistema simplesmente não progride (o dinheiro fica reservado, indisponível, mas intacto). Liveness significa "algo de bom eventualmente acontece" - e é exatamente essa garantia que falta: enquanto o coordenador estiver fora do ar, a transação nunca termina, nem com COMMIT nem com ABORT. Esse é o trade-off clássico e conhecido do 2PC (às vezes citado como "2PC é blocking": ele sacrifica liveness para garantir safety com um protocolo simples - um protocolo que também garantisse liveness sob falha do coordenador precisaria de um mecanismo de consenso mais pesado, como Paxos/Raft ou 3PC, exatamente o que a seção 2 deste roteiro deixa fora de escopo).

**3. No cenário 4, o cliente recebeu um erro mas a transferência se completou depois - isso é aceitável para um banco? O que a API poderia oferecer?**

Não é aceitável como experiência final para quem usa o banco - um "erro" que na verdade significa "deu certo, só não consegui te avisar a tempo" é confuso e, em um sistema real, poderia levar a pessoa a tentar a transferência de novo, duplicando a intenção (ainda que o backend, por ser idempotente, não duplique o efeito). O que falta é uma forma de a pessoa consultar o resultado *real* de forma assíncrona depois de um erro `503`: a API já devolve o `tx_id` da transação no corpo do erro quando ela existe (`TransferenciaResponse`/o `erro.tx_id` no caso de abort explícito), e a Parte F resolve exatamente essa lacuna para o lado "nuvem" - o comprovante gerado pela Lambda `consultar-comprovante`, consultável por `tx_id` via `GET /comprovantes/{tx_id}` no API Gateway, é um canal independente do coordenador que sobrevive à própria instabilidade que causou o erro original. Uma extensão natural (fora do escopo implementado) seria a própria API HTTP das agências expor `GET /2pc/status/{tx_id}` publicamente (hoje é uma rota interna) para que o cliente HTTP comum, não só outra agência, pudesse perguntar "o que aconteceu com essa transação?" depois de um timeout.

**4. Se a líder cair e o Bully eleger outra, quem resolve as transações em andamento da líder antiga? O código cobre esse caso?**

O código cobre parcialmente. As transações em que a líder antiga era **coordenadora**: quando ela mesma reiniciar, `Coordenador.recuperar()` roda antes de aceitar requisições e presume ABORT para o que ficou em `PREPARANDO` - mas enquanto ela está fora do ar, ninguém mais assume essa responsabilidade (nem a nova líder, que não tem o estado de coordenação da antiga - esse estado vive só no disco/volume da agência que caiu, não é replicado). Isso é exatamente o bloqueio da Parte D: os participantes dessa transação ficam em dúvida até a *antiga* líder (não a nova) voltar - a nova liderança do Bully não "herda" transações 2PC pendentes de quem perdeu a liderança. O que falta, e está fora do escopo deste sprint (ver seção 2, "o que este sprint deliberadamente não resolve"): para a nova líder poder assumir transações de coordenação pendentes da antiga, o estado da coordenação precisaria estar em um armazenamento compartilhado entre as agências (ou replicado), não isolado no disco de quem caiu - essencialmente o mesmo problema de fundo que motiva protocolos de consenso mais sofisticados.

### Parte E - Observabilidade das transações (seção 9.3)

**1. O estado das transações só cresce - isso é um problema num sistema real? Que política de limpeza você proporia?**

Sim, é um problema real de capacidade: `coordenacoes` e `participacoes` nunca são removidos do `EstadoDuravel`, então o arquivo `estado-agencia-N.json` cresce indefinidamente com o tempo (e, pior, cada `salvar()` reescreve o arquivo inteiro - a cada transação adicional, uma operação de disco cada vez mais cara). Uma política razoável seria uma limpeza por idade: depois de X dias (ou X horas, dado o volume de um banco de testes), remover transações com `estado == "CONCLUIDA"` (coordenador) ou `estado in ("COMMITADO", "ABORTADO")` (participante) - nunca remover uma transação que ainda está `PREPARANDO`/`DECIDIDA`/`PREPARADO`, porque isso apagaria justamente a informação de que o aborto presumido depende (`Coordenador.recuperar` e `Participante.resolver_em_duvida` olham para esses estados). O cuidado central é: a limpeza só pode remover transações cujo resultado final já foi **confirmado por todos os lados envolvidos** (coordenador sabe que todos os participantes confirmaram - `coord["estado"] == "CONCLUIDA"` já captura isso -, e cada participante só depois de aplicar a decisão final, nunca enquanto ainda está `PREPARADO`), porque remover uma entrada ainda em aberto destruiria exatamente a memória que sustenta a recuperação e o aborto presumido.

**2. Em que situação o vetor ajuda a entender uma falha do 2PC que o horário de parede não ajudaria?**

Quando os relógios de parede das 3 agências não estão perfeitamente sincronizados (o caso comum em qualquer ambiente real, mesmo com NTP, há sempre alguma deriva), comparar só os timestamps `hora_parede` de dois eventos em agências diferentes pode sugerir uma ordem causal que não é real - por exemplo, `2PC_DECISAO_COMMIT` na agência 2 registrado com um `hora_parede` *depois* de `2PC_VOTO_SIM` na agência 0 pareceria correto, mas se o relógio da agência 0 estiver um pouco atrasado, um evento que na verdade aconteceu depois (causalmente) poderia aparecer com timestamp de parede *antes*. O vetor não sofre desse problema: como ele avança por `ao_enviar`/`ao_receber` carregando o "conhecimento" de quem originou cada mensagem, dois eventos ligados por uma cadeia real de causa-e-efeito (ex.: `2PC_PREPARAR_ENVIADO` na agência 2 → `2PC_VOTO_SIM` na agência 0, que recebeu aquele vetor via `ao_receber`) sempre mantêm a relação `ANTES`/`DEPOIS` correta na comparação (`comparar_vetores`), independente de qualquer deriva de relógio. Isso é particularmente valioso para depurar um bug suspeito de condição de corrida no 2PC: se dois eventos em agências diferentes aparecem como `CONCORRENTES` pelo vetor mas o `hora_parede` sugere uma ordem, é o vetor que está dizendo a verdade sobre causalidade - o horário de parede só diz quando o relógio local daquela máquina achava que era, não quem influenciou quem.

### Parte F - Nuvem local com LocalStack (seção 10.7)

**1. Onde a idempotência da Lambda `gerar-comprovante` é garantida? Descreva um cenário de mensagem duplicada.**

Em `serverless/gerar_comprovante/handler.py`, na chamada `tabela.put_item(..., ConditionExpression="attribute_not_exists(tx_id)")`: se já existir um item com aquele `tx_id` na tabela DynamoDB, o DynamoDB rejeita a escrita com `ConditionalCheckFailedException`, que o código captura e simplesmente ignora (`except ... pass`) - ou seja, a segunda tentativa de gravar o índice não falha o processamento da mensagem, só não duplica a linha. Cenário concreto: a Lambda processa a mensagem, grava o comprovante no S3 e o índice no DynamoDB com sucesso, mas o ack da mensagem para o SQS se perde por um problema de rede (a função terminou bem, só a confirmação não voltou) - o SQS, não recebendo o ack dentro do *visibility timeout*, reentrega a mesma mensagem para uma nova execução da Lambda. Sem a `ConditionExpression`, essa segunda execução sobrescreveria o item (inofensivo nesse caso específico, já que o conteúdo é idêntico) ou, em um cenário com contadores/agregações em vez de um PUT simples, duplicaria um efeito cumulativo - a condição garante que a segunda tentativa é um no-op observável, não um evento novo.

**2. Por que `batchItemFailures` em vez de lançar uma exceção quando uma mensagem do lote falha?**

Porque o `event_source_mapping` do SQS entrega **lotes** de mensagens (`--batch-size 5` em `localstack/init.sh`) numa única invocação da Lambda - se o handler lançasse uma exceção não tratada, o runtime da Lambda entenderia que a invocação *inteira* falhou, e o SQS (sem `ReportBatchItemFailures`) reentregaria **todo o lote**, inclusive as mensagens que já tinham sido processadas com sucesso (gravadas no S3/DynamoDB) antes da que falhou - essas mensagens "boas" seriam reprocessadas inutilmente (e, se não fossem idempotentes, duplicadas). Devolver `{"batchItemFailures": [...]}` com `function_response_types=ReportBatchItemFailures` (configurado no `create-event-source-mapping`) diz ao SQS, de forma granular, exatamente *quais* `messageId` devem voltar para a fila - só essas são reentregues; as que já foram confirmadas como processadas (não aparecem na lista) são removidas da fila normalmente, mesmo tendo vindo no mesmo lote de uma que falhou.

**3. Se a coordenadora cair entre decidir e publicar no SNS, o comprovante nunca será gerado. Isso é aceitável? Como aplicar o padrão outbox?**

Não é totalmente aceitável para um sistema de produção (mesmo sendo aceitável *neste* sprint, porque a nuvem é deliberadamente "fora do caminho crítico" - a transferência em si não é afetada, só o comprovante deixa de existir), porque a pessoa titular da conta perderia o comprovante de uma transferência que de fato aconteceu, sem nenhum sinal de que isso ocorreu. O padrão outbox resolveria isso trocando a publicação "direta" (chamar o SNS dentro do mesmo código que decide) por uma publicação **transacional**: ao gravar a decisão em disco (o mesmo `estado.salvar()` que já grava `coord["decisao"]` em `Coordenador.coordenar`), gravar também, atomicamente, uma linha numa "tabela de outbox" (aqui, poderia ser literalmente mais uma lista dentro do mesmo `EstadoDuravel`, já que ele grava tudo atomicamente de qualquer forma) com o evento pendente de publicação. Um processo separado (um loop periódico, análogo ao `iniciar_reentrega` do coordenador) leria essa tabela e tentaria publicar no SNS repetidamente até confirmar sucesso, só então marcando o evento como publicado - dessa forma, a gravação da decisão e o registro da *intenção* de publicar são a mesma operação atômica, e uma queda entre "decidir" e "publicar de fato" nunca perde essa intenção, só atrasa a publicação até a agência (ou o processo de outbox) voltar.

**4. Compare containers e serverless para o ICEIBank. Por que 2PC seria má ideia dentro de uma função serverless?**

Containers (as agências) são o modelo certo para um processo que precisa manter **estado de longa duração em memória e disco** (as contas, o relógio vetorial, os loops de reentrega/resolução de dúvida rodando continuamente em background) e que precisa estar **sempre disponível** para responder (participante/coordenador do 2PC, consultas de saldo) - o custo é que você paga (ou, localmente, mantém rodando) a máquina o tempo todo, esteja ela recebendo requisições ou não. Serverless (as Lambdas) é o modelo certo para a geração do comprovante justamente porque esse trabalho é **esporádico e sem estado entre invocações** (cada mensagem da fila é processada de forma independente, sem precisar "lembrar" nada de uma invocação para a outra - todo o estado que importa já está no S3/DynamoDB) - você só paga pelo tempo de execução real, e o provedor cuida de escalar automaticamente se o volume de comprovantes picar. Rodar o 2PC *dentro* de uma função serverless seria uma má ideia porque o protocolo depende de um processo que (a) mantém estado em memória entre uma chamada e outra enquanto aguarda respostas de outros participantes (uma Lambda não garante isso - cada invocação pode rodar num ambiente novo, sem nada da anterior), e (b) precisa ficar vivo continuamente para os loops de reentrega e resolução de dúvida (uma Lambda é cobrada e projetada para rodar só durante uma invocação, não para manter um `while True` em background por tempo indeterminado) - encaixar o 2PC em Lambda exigiria externalizar todo o estado do protocolo para um banco de dados compartilhado e reconstruir os loops periódicos como triggers agendados (ex.: EventBridge), uma complexidade bem maior do que simplesmente manter o coordenador/participante num processo de longa duração, que é exatamente o que os containers já oferecem de graça.

**5. O LocalStack é um emulador - cite um aspecto em que a AWS real se comportaria de forma diferente.**

Latência e limites de cold start: no LocalStack, a primeira invocação de uma Lambda "prepara o ambiente de execução" localmente (geralmente levando poucos segundos, dentro de um container Docker que o próprio LocalStack sobe), mas na AWS real o cold start de uma função pode variar muito mais dependendo da região, do tamanho do pacote de deploy, da VPC configurada (uma Lambda dentro de uma VPC privada historicamente tinha cold starts bem mais longos, embora a AWS tenha melhorado isso nos últimos anos) e de limites de concorrência da conta - um comportamento que só se observa testando contra a infraestrutura real, nunca contra um emulador local sem esses fatores de rede/infraestrutura compartilhada. Outro ponto citado no próprio roteiro (seção 10.1): a *disponibilidade de serviços por plano* é diferente - o LocalStack Hobby (gratuito) não inclui tudo (ex.: ECS fica de fora, usado aqui como funcionalidade adicional opcional), uma limitação que não existe (ou existe de forma diferente, por cota e custo, não por ausência do serviço) numa conta AWS real.

### Funcionalidade adicional - testes automatizados do 2PC

**O que faz:** `agencia/tests/test_participante.py` e `agencia/tests/test_coordenador.py` (17 casos, todos passando - `python -m unittest discover -s tests`, 44 testes no total do projeto, sem regressão nos Sprints 1-3) cobrem, com mocks (sem rede real, sem Docker), os caminhos centrais do 2PC: voto SIM com reserva, voto NAO por saldo insuficiente ou conta inexistente, idempotência de `preparar`/`decidir`, aplicação de COMMIT/ABORT, resolução de dúvida (sucesso e bloqueio), decisão COMMIT/ABORT do coordenador, timeout de participante contando como NAO, e aborto presumido na recuperação.

**Por que essa escolha:** o 2PC é a parte do sprint com a lógica mais sutil e mais fácil de quebrar silenciosamente numa refatoração futura (ex.: trocar a ordem de "gravar antes de responder" por engano) - testes automatizados que não dependem de Docker nem de uma conta LocalStack real são o que garante, de forma repetível e rápida (os 44 testes rodam em ~3 segundos), que essas invariantes continuam valendo a cada mudança, sem depender de alguém lembrar de reproduzir manualmente os 5 cenários de falha da Parte D antes de cada commit.

**Evidência:** execução real nesta sessão - `python -m unittest discover -s tests -v` terminando em `OK` (44 testes). Ver também a tabela de cenários reais da Parte D acima, que reproduz (fora dos testes automatizados) os mesmos invariantes com processos de verdade.

### Pendências explícitas do Sprint 4

Ver `GUIA_PENDENCIAS_SPRINT4.md` para o passo a passo de tudo que depende de Docker Desktop e de uma conta LocalStack (não disponíveis neste ambiente de desenvolvimento): os 13 prints da seção 4.2, a validação do `docker compose up --build` do zero, e a Parte F contra o LocalStack real.
