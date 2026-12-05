# Roteiro de Projeto - Sprint 4: ICEIBank

**Disciplina:** Laboratório de Desenvolvimento de Aplicações Móveis e Distribuídas

**Unidade:** U5 - Computação em Nuvem

**Professores:** T1 - Cleiton Silva Tavares · T2 - Cristiano de Macedo Neto

**Modalidade:** Projeto individual, ao longo do sprint (não é uma atividade de aula única)

**Valor:** 20 pontos (Sprint 4 de 4)

**Pré-requisito:** ter concluído os Sprints 1, 2 e 3 (particionamento, relógios de Lamport e vetorial, API REST/MVC, autenticação JWT, frontend web, mensageria via RabbitMQ, eleição de líder pelo algoritmo de Bully e app Flutter offline-first do ICEIBank).

> **Nota de transparência (uso de IA):** este roteiro foi diagramado e organizado com apoio do Claude (Anthropic), utilizado de forma responsável apenas para redação, estruturação e revisão do material - incluindo a validação do código de exemplo, que foi executado e testado (3 agências reais como processos separados, com quedas injetadas no coordenador e nos participantes, em 41 verificações automatizadas repetidas 3 vezes) antes da publicação. O que NÃO foi testado de ponta a ponta: (1) o build das imagens Docker e o `docker compose up`: só a sintaxe do Dockerfile e do docker-compose.yml foi validada; (2) a Parte F rodando em um LocalStack real: o código de nuvem (publicação no SNS, função Lambda, criação dos recursos) foi exercitado contra um emulador diferente (moto), que fala a mesma API da AWS, mas não é o LocalStack, e as Lambdas nunca foram executadas dentro dele.

---

## 1. Visão geral do projeto: ICEIBank

Relembrando o mapeamento completo dos 4 sprints:

| Sprint | Unidade da ementa | Tecnologia | Conceito de Sistemas Distribuídos aplicado |
| --- | --- | --- | --- |
| 1 | U2 - Desenvolvimento Web | API REST / MVC | Relógio lógico de Lamport |
| 2 | U3 - Comunicação indireta | Mensageria / Pub-Sub | Relógio vetorial |
| 3 | U4 - Desenvolvimento Móvel | App Flutter | Consenso (eleição de líder) |
| 4 (este) | U5 - Computação em Nuvem | Containers | Transações distribuídas (2PC/Saga) |

## 2. Escopo desta entrega (Sprint 4)

Desde o Sprint 1 existe uma falha escondida no ICEIBank. Quando uma transferência cruza agências, o Sprint 2 debita a conta de origem primeiro e só depois publica a mensagem de crédito no RabbitMQ. Se a agência cair, ou a mensagem se perder, entre essas duas etapas, o dinheiro sai de uma conta e nunca chega na outra. O roteiro do Sprint 1 já avisava: esse é "exatamente o problema que o Sprint 4 vai resolver".

Neste sprint você resolve esse problema com um protocolo de transação distribuída: o Two-Phase Commit (2PC). E a líder eleita pelo Bully no Sprint 3, que até aqui era só informativa, ganha finalmente um trabalho: ela é a coordenadora de cada transferência. As duas agências envolvidas (a do débito e a do crédito) são as participantes.

O 2PC só tem sentido se os participantes conseguem lembrar de promessas depois de uma queda. Por isso, o sprint também introduz persistência em disco (até agora as contas viviam em um `Map` na memória) e containers com volumes (Docker), que é o que permite derrubar e reiniciar uma agência de verdade, e ainda assim preservar o estado. Por fim, o sistema ganha uma nuvem: usando o LocalStack (um emulador local da AWS), as agências continuam em containers e passam a conviver com componentes serverless (função Lambda, fila, tópico, bucket e tabela), exatamente como seriam na AWS real.

### O que este sprint entrega

- Estado das agências (contas, reservas e transações) persistido em disco de forma atômica
- As 3 agências rodando em containers Docker, orquestradas com `docker compose`, com volumes e reinício automático
- 2PC completo: fase de votação, fase de decisão, reserva de fundos, idempotência
- Recuperação após falhas: do coordenador (aborto presumido) e dos participantes (consulta ao coordenador)
- Rotas internas (Bully e 2PC) protegidas por um segredo compartilhado entre as agências
- Testes de falha reproduzíveis, com injeção de quedas em pontos exatos do protocolo
- Um script que mostra o estado das transações em cada agência
- Nuvem local com LocalStack: as agências em containers e um fluxo serverless (SNS, SQS, Lambda, S3 e DynamoDB) que emite o comprovante de cada transferência

### O que este sprint deliberadamente NÃO resolve

- **O bloqueio do 2PC.** Se o coordenador cair depois de os participantes votarem SIM, eles ficam "em dúvida" e não podem decidir sozinhos: o dinheiro reservado fica preso até o coordenador voltar. Você vai provocar e observar isso na Parte D. Resolver de verdade exigiria outro protocolo (3PC, Paxos/Raft) e está fora do escopo.
- **A líder como ponto único de falha.** Se a líder cair, as transferências param até o Bully eleger outra. Transações em andamento são resolvidas na recuperação, não por quem assume a liderança.
- **Persistência de nível de produção.** Gravar o arquivo de estado inteiro a cada mudança é uma simplificação didática. Um banco real usaria um banco de dados com write-ahead log.
- **O relógio vetorial reinicia em zero quando a agência reinicia** (ele não é persistido). Isso é uma limitação conhecida e é tema da Pergunta 3 da Parte A.

### 2.1 Funcionalidade adicional (obrigatória)

Mesma regra dos sprints anteriores (detalhes no roteiro do Sprint 1, seção 2.1). Documente em `RESPOSTAS.md`, evidencie com print em `evidencias/sprint4/`, e faça um commit próprio.

Exemplos possíveis para este sprint:

- **Saga com compensação:** implementar a transferência alternativa pelo padrão Saga (debita; credita; se o crédito falhar, estorna o débito), selecionável por um parâmetro, e comparar com o 2PC no `RESPOSTAS.md`.
- **Dead-letter queue:** na fila SQS da Parte F (ou no RabbitMQ do Sprint 2), mensagens que falham repetidamente vão para uma fila separada, para inspeção.
- **Padrão outbox:** garantir que nenhum evento de comprovante se perca se a coordenadora cair entre decidir e publicar (veja a Pergunta 3 da Parte F).
- **Implantação na AWS real:** repetir a Parte F em uma conta AWS de verdade (cuidado com custos e com credenciais).
- **Containers gerenciados:** rodar as agências no ECS emulado, se o seu plano do LocalStack incluir esse serviço.
- **Timeouts configuráveis:** o prazo do voto, o intervalo de reentrega e o de resolução de dúvida passam a vir de variáveis de ambiente.
- **Endpoint de saúde:** `GET /saude` (público) que o `docker compose` usa em um `healthcheck`.

### 2.2 Linguagens

O backend continua na mesma linguagem escolhida no Sprint 1 (Java ou Python - neste projeto, **Python/FastAPI**). O código de exemplo original deste roteiro está em Node.js/Express, apenas como referência ilustrativa dos materiais da disciplina (a seção 11 traz orientações para adaptar às duas linguagens de entrega).

O app Flutter não muda neste sprint, mas não pode quebrar: a transferência agora passa pelo 2PC e pode demorar um pouco mais ou voltar com `422` (abortada). Confirme que o app trata esses casos.

## 4. Preparação do ambiente

Mesma convenção dos sprints anteriores: Windows com PowerShell.

- Docker Desktop instalado e em execução (`docker --version` e `docker compose version` respondendo)
- Uma conta no LocalStack e o seu token de autenticação (veja a Parte F). Desde 2026 o LocalStack exige conta e token até para o uso gratuito. Confira as condições vigentes na página de preços antes de começar: elas mudam. Não é preciso conta na AWS nem cartão de crédito.
- O backend dos Sprints 1 a 3 continua sendo a base. Neste sprint você o reorganiza, não o descarta.

### 4.2 Evidências de teste

Mesma convenção: prints reais, com `Get-Date` visível em algum terminal.

- `evidencias/sprint4/compose-up.png` - `docker compose ps` com as 3 agências no ar
- `evidencias/sprint4/persistencia-volume.png` - uma agência reiniciada (`docker compose restart`) mantendo o saldo
- `evidencias/sprint4/token-interno-401.png` - uma rota interna recusando a chamada sem o token (401)
- `evidencias/sprint4/2pc-commit.png` - uma transferência entre agências concluída, com os logs mostrando as duas fases
- `evidencias/sprint4/2pc-abort.png` - uma transferência abortada (saldo insuficiente) sem nenhum efeito residual
- `evidencias/sprint4/falha-participante.png` - a queda de um participante e a resolução automática
- `evidencias/sprint4/falha-coordenador.png` - a queda do coordenador e a recuperação
- `evidencias/sprint4/bloqueio.png` - o bloqueio do 2PC: reserva presa com o coordenador fora do ar
- `evidencias/sprint4/transacoes-js.png` - a saída do script de observabilidade (`transacoes.py`, nesta implementação)
- `evidencias/sprint4/localstack-saude.png` - o LocalStack no ar, com os serviços usados disponíveis (`/_localstack/health`)
- `evidencias/sprint4/comprovante-s3-dynamo.png` - o comprovante de uma transferência no S3 e o registro no DynamoDB
- `evidencias/sprint4/api-comprovante.png` - a consulta de um comprovante pela API (segunda Lambda)
- `evidencias/sprint4/nuvem-fora-do-ar.png` - uma transferência concluindo normalmente com o LocalStack parado

### 4.3 Portas exclusivas

Em containers, cada agência escuta em sua porta (4000, 4001, 4002), mapeada para a sua máquina.

### 4.4 Disciplina de commits

Trabalho individual, commits pequenos e incrementais ao longo das 3 semanas.

## 5. Parte A - Persistência, containers e rotas internas protegidas

Ver `agencia/app/services/armazenamento.py` (estado durável com escrita atômica: arquivo temporário + `fsync` + `os.replace`), `agencia/app/config.py` (hosts via variável de ambiente, para containers se enxergarem pelo nome do serviço) e `agencia/Dockerfile` / `docker-compose.yml` (volumes nomeados por agência, `restart: on-failure`).

As rotas internas (`/bully/eleicao`, `/bully/coordenador`, `/2pc/*`) passam a exigir o cabeçalho `X-Internal-Secret` (o mesmo segredo que já protegia `/interno/*` desde o Sprint 2 - variável `ICEI_INTERNAL_SECRET`). `GET /bully/lider` continua pública, pois o app Flutter consulta sem o segredo.

## 6. Parte B - O participante do 2PC

Ver `agencia/app/services/participante.py`. Ao votar SIM num débito, reserva o valor (`conta.reservado`) e grava a promessa em disco **antes** de responder. Ao receber a decisão, aplica (COMMIT) ou descarta (ABORT) de forma idempotente. Se votou SIM e a decisão nunca chega, consulta o coordenador periodicamente (`resolver_em_duvida`).

A injeção de falhas (`agencia/app/services/falhas.py`) derruba o processo uma única vez, num ponto exato do protocolo, controlada pela variável `FALHA_2PC`.

## 7. Parte C - O coordenador, a recuperação e a nova `transferir`

Ver `agencia/app/services/coordenador.py`. Decisão gravada em disco antes de ser comunicada (ponto sem volta); COMMIT só se todos votaram SIM; reentrega periódica aos participantes que não confirmaram; aborto presumido na recuperação para transações que ficaram "PREPARANDO".

A rota pública `POST /transferencias` (`agencia/app/controllers/transferencias_controller.py`) encaminha para a líder quando a agência que recebeu o pedido não é a coordenadora.

## 8. Parte D - Testes de falha

Pontos de falha disponíveis (variável `FALHA_2PC`): `participante-apos-votar`, `participante-antes-de-aplicar`, `coordenador-antes-de-decidir`, `coordenador-apos-decidir`.

Cenários: (1) participante fora do ar antes da transferência; (2) participante cai depois de votar; (3) coordenador cai antes de decidir; (4) coordenador cai depois de decidir COMMIT; (5) o bloqueio do 2PC (coordenador fica fora do ar de propósito). Ver `RESPOSTAS.md` para os resultados observados.

## 9. Parte E - Observabilidade das transações

Ver `agencia/transacoes.py` - consulta `/2pc/transacoes` em cada agência e mostra coordenações e participações em andamento.

## 10. Parte F - Nuvem local com LocalStack

Arquitetura: a coordenadora publica (melhor esforço, fora do caminho crítico) no tópico SNS `iceibank-transferencias-concluidas`; uma fila SQS (`comprovantes`) inscrita nele aciona a Lambda `gerar-comprovante` (`serverless/gerar_comprovante/handler.py`), que grava o comprovante no S3 e um índice no DynamoDB; a Lambda `consultar-comprovante` (`serverless/consultar_comprovante/handler.py`), exposta por um API Gateway, devolve o comprovante por `tx_id`. Recursos criados por `localstack/init.sh`.

## 11. Adaptação para Python (linguagem de entrega deste projeto)

Esta implementação já está em Python/FastAPI (ver `agencia/app/services/`). Pontos de adaptação em relação ao exemplo em Node do roteiro original:

- Estado durável: `os.fsync` + `os.replace` (atômico no mesmo filesystem) em vez de `fs.fsyncSync` + `fs.renameSync`.
- Concorrência: cada serviço (`Participante`, `Coordenador`) tem seu próprio `threading.Lock`, análogo ao `self._lock` do `ServicoBully` do Sprint 3.
- Timeouts: `httpx` com `timeout=` em toda chamada interna (`cliente_interno.py`); todo timeout conta como voto NAO.
- Tarefas periódicas: `threading.Thread` com um loop `while not evento.wait(intervalo)`, mesmo padrão do heartbeat do Bully.
- Função serverless: Python com `boto3` (incluído no runtime da Lambda).

## 12. Checklist de entrega

- [x] Estado das agências persistido em disco com escrita atômica (Parte A)
- [x] 3 agências em containers, com volumes e reinício automático (código pronto - `docker compose up` a validar no seu ambiente com Docker)
- [x] Rotas internas protegidas por token, com `GET /bully/lider` mantido público
- [x] Participante do 2PC: reserva de fundos, voto durável, idempotência (Parte B)
- [x] Coordenador: decisão durável, reentrega e aborto presumido (Parte C)
- [x] A transferência entre agências usa o 2PC e não debita sem creditar
- [ ] Os 5 cenários de falha executados e documentados via Docker (ver `GUIA_PENDENCIAS_SPRINT4.md`)
- [ ] Bloqueio do 2PC provocado e observado de propósito via Docker
- [x] Script `transacoes.py` funcionando (Parte E)
- [ ] LocalStack no ar e a função `gerar-comprovante` produzindo comprovantes no S3 e no DynamoDB (código pronto - a validar com uma conta LocalStack)
- [x] Segunda função Lambda (consulta de comprovante) exposta por API, implementada (Parte F)
- [ ] Uma transferência concluindo normalmente com o LocalStack parado (a validar)
- [x] Segredos fora do repositório (`.env` no `.gitignore`)
- [x] JWT, frontend web, mensageria (Sprint 2 - alertas de saldo baixo), Bully e app Flutter continuam funcionando sem regressão
- [ ] Pelo menos uma funcionalidade adicional implementada e documentada
- [ ] Pasta `evidencias/sprint4/` com os 12 prints indicados na seção 4.2
- [x] `RESPOSTAS.md` atualizado
- [x] Declaração de uso de IA

## 13. Critérios de avaliação (20 pontos)

| Critério | Pontos | O que é observado |
| --- | --- | --- |
| Persistência e containerização | 3 | Escrita atômica; `docker compose` funcionando do zero; volumes preservando o estado após reinício |
| 2PC: participante e coordenador | 4 | Duas fases corretas; reserva de fundos; decisão e voto duráveis; idempotência; commit só com todos SIM |
| Recuperação e testes de falha | 3 | Os cenários da Parte D executados e documentados; invariante verificado; o bloqueio explicado, não escondido |
| Nuvem local com LocalStack: containers + serverless | 4 | Fluxo SNS, SQS, Lambda, S3 e DynamoDB funcionando; segunda função implementada; idempotência; nuvem fora do caminho crítico; segredos tratados conscientemente |
| Segurança das rotas internas e integração com o Bully | 1 | Token interno funcionando; líder realmente coordenando as transferências |
| Observabilidade | 1 | `transacoes.py` e logs permitindo acompanhar o protocolo |
| Continuidade (JWT, frontend, mensageria, app) | 1 | O que já funcionava continua funcionando sem regressão |
| Funcionalidade adicional | 1 | Funcionalidade nova e genuína, funcionando e documentada |
| Commits | 1 | Histórico incremental ao longo do sprint |
| Respostas às questões | 1 | Compreensão demonstrada, com referência ao comportamento observado nos testes |

A ponderação exata é definida pelo professor responsável pela turma (T1 ou T2), conforme os critérios apresentados em sala.
