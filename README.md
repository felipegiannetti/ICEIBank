# ICEIBank

Banco simplificado, particionado em agências independentes, desenvolvido como projeto de sistemas distribuídos ao longo do semestre. Cada sprint evolui sobre o código do anterior e aplica um conceito diferente de sistemas distribuídos sobre o mesmo domínio: transferência de dinheiro entre contas.

| Sprint | Unidade da ementa | Tecnologia | Conceito de sistemas distribuídos |
|---|---|---|---|
| 1 | Desenvolvimento Web | API REST / MVC | Relógio lógico de Lamport |
| 2 | Comunicação indireta | Mensageria / Pub-Sub | Relógio vetorial |
| 3 | Desenvolvimento Móvel | App Flutter | Consenso (eleição de líder) |
| **4 (este)** | Computação em Nuvem | Containers | Transações distribuídas (2PC/Saga) |

---

## Sumário

- [Visão geral](#visão-geral)
- [Arquitetura](#arquitetura)
- [Tecnologias](#tecnologias)
- [Estrutura do repositório](#estrutura-do-repositório)
- [Como rodar o projeto](#como-rodar-o-projeto)
- [Endpoints da API](#endpoints-da-api)
- [Relógio vetorial](#relógio-vetorial)
- [Mensageria (RabbitMQ)](#mensageria-rabbitmq)
- [Eleição de líder (Bully)](#eleição-de-líder-bully)
- [App mobile (Flutter)](#app-mobile-flutter)
- [Sincronização offline-first](#sincronização-offline-first)
- [Autenticação (JWT)](#autenticação-jwt)
- [Funcionalidades adicionais](#funcionalidades-adicionais)
- [Frontend](#frontend)
- [Limitação conhecida](#limitação-conhecida-e-proposital)
- [Evidências e vídeo de apresentação](#evidências-e-vídeo-de-apresentação)
- [Documentação de decisões e respostas](#documentação-de-decisões-e-respostas)
- [Roadmap](#roadmap)

---

## Visão geral

### Sprint 1 (concluído)

Cada agência do banco é um serviço REST independente (arquitetura MVC), com endpoints para criar conta, consultar saldo, depositar, sacar e transferir, autenticação via **JWT** e um **frontend web em React**. Toda operação era registrada com um **relógio lógico de Lamport**. A transferência entre agências era uma chamada REST síncrona direta — se a agência de destino estivesse fora do ar, a chamada falhava na hora e o débito já aplicado ficava "pendurado" (inconsistência conhecida e proposital).

### Sprint 2 (concluído)

Substitui a chamada REST direta entre agências por **mensageria assíncrona (RabbitMQ, Publish/Subscribe)**: a agência de origem publica um evento numa exchange, e a agência de destino consome quando puder — mesmo que esteja temporariamente fora do ar. Como consequência direta dessa mudança, o **relógio de Lamport dá lugar ao relógio vetorial**, que permite determinar com certeza se dois eventos são causalmente relacionados ou genuinamente concorrentes.

O que esse sprint entregou:
- RabbitMQ configurado (exchange `topic`, uma fila por agência, dead-letter queue).
- Relógio vetorial substituindo o relógio de Lamport.
- Transferência entre agências publicada como mensagem, consumida de forma assíncrona.
- Um script de linha do tempo que identifica pares de eventos comprovadamente **concorrentes** entre agências diferentes.
- Quatro funcionalidades adicionais: dead-letter queue, confirmação de entrega, fila de auditoria e notificação de saldo baixo.
- Particionamento, JWT e o frontend do Sprint 1 continuam funcionando (regressão verificada).

O que esse sprint melhorou, e o que ainda não resolveu: a mensageria durável resolve o problema mais visível do Sprint 1 — uma mensagem publicada para uma agência fora do ar não se perde mais, fica retida na fila até a agência voltar. Mas isso **não** resolve tudo: como as contas ainda vivem em memória (sem persistência em disco/banco), se a agência de destino **reiniciar** antes de consumir a mensagem, a conta que deveria receber o crédito não existe mais quando a agência volta — a mensagem chega, mas não encontra onde aplicar o valor (esse cenário exato é reproduzido e documentado; ver [Limitação conhecida](#limitação-conhecida-e-proposital)).

### Sprint 3 (concluído)

As 3 agências, que até aqui operavam como pares, passam a eleger uma **líder** entre si usando o **algoritmo de Bully** (GARCIA-MOLINA, 1982): a agência de maior ID entre as ativas sempre vence, e um **heartbeat** periódico detecta a queda da líder e dispara failover automático. Nasce também o primeiro cliente mobile do projeto — um **app Flutter** que reaproveita a mesma API REST do frontend web, com um painel mostrando a líder atual em tempo real. Por ser o primeiro cliente mobile, o app segue o paradigma **offline-first**: continua funcionando com dados em cache e registra operações mesmo sem conexão, sincronizando tudo automaticamente ao reconectar — reaproveitando o **relógio vetorial** do Sprint 2, agora para detectar conflitos entre uma operação feita offline e mudanças que aconteceram na agência nesse meio-tempo.

O que este sprint entrega:
- Algoritmo de Bully (eleição + coordenador) entre as 3 agências, com heartbeat e failover automático.
- Um script (`historico_lideranca.py`) que reconstrói a linha do tempo de lideranças a partir dos logs das 3 agências.
- Um app Flutter com o fluxo bancário completo (login, saldo, depósito, saque, transferência) e um painel de liderança atualizado automaticamente.
- Um endpoint de sincronização (`POST /contas/{id}/sincronizar`) que usa o relógio vetorial para detectar conflitos entre operações offline e mudanças concorrentes na agência.
- Um app Flutter offline-first: armazenamento local (Hive), fila de operações pendentes, UI otimista e sincronização automática ao reconectar.
- Três funcionalidades adicionais: eleição sob demanda, indicador de agências ativas e histórico de líderes na tela.
- Particionamento, JWT, mensageria/relógio vetorial e o frontend web dos Sprints 1/2 continuam funcionando (regressão verificada).

O que este sprint deliberadamente não resolvia: a líder eleita era, por enquanto, só informativa — nenhuma operação do banco era coordenada por ela. Esse é exatamente o papel que ela assume no **Sprint 4** (ver abaixo), coordenando transações distribuídas (2PC) entre agências. A detecção de conflito offline-first continua propositalmente simples: sinaliza que algo mudou na agência enquanto o app estava offline, mas não tenta resolver o conflito sozinha (ver [Sincronização offline-first](#sincronização-offline-first)).

### Sprint 4 (este)

Desde o Sprint 1 havia uma falha escondida: numa transferência entre agências, o débito na origem e o crédito no destino nunca eram atômicos — se a agência caísse (ou a mensagem se perdesse) entre as duas etapas, o dinheiro saía de uma conta e nunca chegava na outra. Este sprint resolve isso com um protocolo de **transação distribuída de verdade: Two-Phase Commit (2PC)**. A líder eleita pelo Bully no Sprint 3, até aqui só informativa, ganha um trabalho: ela coordena cada transferência, perguntando a cada agência envolvida (a do débito e a do crédito) se pode se comprometer (fase de votação) antes de decidir COMMIT ou ABORT (fase de decisão) e comunicar o resultado a todas.

O 2PC só faz sentido se as agências lembram de promessas depois de cair — por isso o sprint também introduz **persistência em disco** (as contas, antes só em memória, agora são gravadas de forma atômica a cada mudança) e **containers Docker com volumes**, que permitem derrubar e reiniciar uma agência de verdade sem perder o estado. Por fim, o sistema ganha uma nuvem: com o **LocalStack** (emulador local da AWS), as agências continuam em containers e passam a conviver com um fluxo serverless (SNS → SQS → Lambda → S3/DynamoDB) que emite o comprovante de cada transferência.

O que este sprint entrega:
- Estado durável por agência (contas, reservas e transações 2PC), gravado de forma atômica (arquivo temporário + `fsync` + `os.replace`).
- As 3 agências em containers Docker (`docker-compose.yml`), com volumes nomeados e `restart: on-failure`.
- 2PC completo: participante (`agencia/app/services/participante.py` - voto durável, reserva de fundos, idempotência, resolução de dúvida) e coordenador (`coordenador.py` - decisão durável, reentrega, aborto presumido).
- As rotas internas (Bully e 2PC) protegidas pelo mesmo segredo compartilhado que já existia desde o Sprint 2 (`X-Internal-Secret`); `GET /bully/lider` continua pública.
- Injeção de falhas reproduzível em 4 pontos exatos do protocolo (`agencia/app/services/falhas.py`) para os testes de recuperação.
- Um script de observabilidade (`agencia/transacoes.py`) que mostra o estado das transações 2PC em cada agência.
- Nuvem local com LocalStack: duas funções Lambda em Python (`serverless/`) e o script que cria os recursos AWS (`localstack/init.sh`).
- Particionamento, JWT, mensageria (alertas de saldo baixo), Bully e o app Flutter dos sprints anteriores continuam funcionando sem regressão (44 testes automatizados, incluindo 17 novos para o 2PC).

O que esse sprint melhorou, e o que ainda não resolve: a atomicidade do 2PC fecha o buraco do Sprint 1 — uma transferência agora é tudo-ou-nada, mesmo sob queda de uma das agências (validado com processos reais e falhas injetadas de verdade, e depois reproduzido contra Docker/LocalStack reais; ver a nota de transparência do Sprint 4 no [`RESPOSTAS.md`](RESPOSTAS.md)). O preço é o **bloqueio do 2PC**: se o coordenador cair depois que os participantes já votaram SIM, o dinheiro fica reservado e preso até ele voltar — ninguém mais pode decidir por ele. Resolver isso de verdade exigiria outro protocolo (3PC, Paxos/Raft), fora do escopo deste sprint. A mensageria do Sprint 2 (crédito/confirmação entre agências) sai de uso nas transferências, substituída pelo 2PC; a fila de alerta de saldo baixo continua ativa.

---

## Arquitetura

### Particionamento

Cada conta pertence a exatamente **uma** agência (partição, não replicação): dado o número da conta, a agência responsável é `id_conta % 3`. O número de agências é fixo em 3.

```
conta 0 → agência 0        conta 3 → agência 0
conta 1 → agência 1        conta 4 → agência 1
conta 2 → agência 2        conta 5 → agência 2
```

### MVC explícito no backend

```
agencia/app/
├── models/          → dados e regras de domínio (Conta, ContaStore, limite diário)
├── views/           → schemas Pydantic de request/response (camada de serialização)
├── controllers/     → rotas FastAPI (auth, contas, transferências, interno, bully)
└── services/        → relógio vetorial, mensageria (RabbitMQ), handlers, bully, histórico de liderança, registro de eventos
```

### Transferência local vs. entre agências

- **Local** (origem e destino na mesma agência): débito e crédito acontecem no mesmo processo, carimbados com `evento_local()`.
- **Entre agências**: a agência de origem debita localmente, publica um evento na exchange do RabbitMQ (`ao_enviar()`) e responde `200` informando que a transferência foi **publicada** (`status: PENDENTE`) — a aplicação do crédito é assíncrona. A agência de destino consome a mensagem quando puder (`ao_receber()`), aplica o crédito e publica uma confirmação de volta, que a origem consome e usa para atualizar o status da transferência (`CONFIRMADA`/`FALHOU`). Se a **publicação** falhar de forma confirmada (broker fora do ar, mensagem não roteável), o débito e o consumo do limite diário são estornados na hora.

### Consenso: eleição de líder (Sprint 3)

As 3 agências continuam sendo pares para as operações bancárias — a eleição de líder (ver [Eleição de líder (Bully)](#eleição-de-líder-bully)) é um mecanismo de consenso independente, ainda só informativo (nenhuma operação é coordenada pela líder nesta sprint; isso é o Sprint 4).

---

## Tecnologias

**Backend**
- Python 3.12 + [FastAPI](https://fastapi.tiangolo.com/)
- [PyJWT](https://pyjwt.readthedocs.io/) — emissão/validação de tokens JWT
- [bcrypt](https://pypi.org/project/bcrypt/) — hash de senha
- [pika](https://pika.readthedocs.io/) — cliente RabbitMQ (AMQP)
- [python-dotenv](https://pypi.org/project/python-dotenv/) — carrega `agencia/.env`
- [httpx](https://www.python-httpx.org/) — chamadas HTTP entre agências (eleição de líder, heartbeat)
- Armazenamento em memória (sem banco de dados, por escopo do projeto)

**Infraestrutura**
- [RabbitMQ](https://www.rabbitmq.com/) — local via Docker (desenvolvimento) ou [CloudAMQP](https://www.cloudamqp.com/) (broker gerenciado)

**Frontend**
- [React 18](https://react.dev/) + [Vite](https://vitejs.dev/)
- [react-router-dom](https://reactrouter.com/)
- CSS puro (sem framework), com paleta azul/roxo/branco e componentes inspirados em apps bancários

**App mobile (Sprint 3)**
- [Flutter](https://flutter.dev/) 3.x / Dart 3.x
- [provider](https://pub.dev/packages/provider) — gerenciamento de estado (`ChangeNotifier`)
- [http](https://pub.dev/packages/http) — cliente HTTP
- [hive](https://pub.dev/packages/hive) / [hive_flutter](https://pub.dev/packages/hive_flutter) — armazenamento local (cache + fila offline)
- [connectivity_plus](https://pub.dev/packages/connectivity_plus) — detecção de conectividade

---

## Estrutura do repositório

```
ICEIBank/
├── agencia/                        # Backend — serviço de agência (FastAPI)
│   ├── requirements.txt
│   ├── .env.example                # variáveis de ambiente (copie para .env)
│   ├── app/
│   │   ├── main.py                 # monta a app, CORS, lifespan (publicador + consumidores + bully)
│   │   ├── config.py                # particionamento, portas, segredos, topologia RabbitMQ, timeouts do Bully
│   │   ├── security.py              # JWT, hash de senha, autorização por dono
│   │   ├── models/conta.py          # Conta, ContaStore, limite diário
│   │   ├── views/                   # schemas Pydantic (request/response), inclui bully_view.py
│   │   ├── controllers/             # rotas: auth, contas, transferências, interno (DLQ), bully
│   │   └── services/
│   │       ├── relogio_vetorial.py        # RelogioVetorial + comparar_vetores + obter_vetor_atual
│   │       ├── event_log.py               # RegistroEventos (JSONL)
│   │       ├── mensageria.py              # Publicador, Consumidor, topologia RabbitMQ
│   │       ├── handlers.py                # handlers de crédito/confirmação/alerta
│   │       ├── bully_service.py           # algoritmo de Bully + heartbeat (Sprint 3)
│   │       └── historico_lideranca.py     # reconstrói a linha do tempo de líderes (Sprint 3)
│   ├── data/                        # logs *.jsonl gerados em runtime (não versionado)
│   ├── mesclar_logs.py              # linha do tempo unificada + pares concorrentes
│   ├── historico_lideranca.py       # script standalone - linha do tempo de líderes (Sprint 3)
│   ├── auditor.py                   # consumidor independente (fila de auditoria)
│   └── tests/                       # testes unitários (relógio vetorial, bully, sincronização, histórico)
├── frontend/                        # Frontend web — React + Vite
│   └── src/
│       ├── api/client.js            # cliente HTTP (injeta JWT, trata erros)
│       ├── context/AuthContext.jsx
│       ├── components/              # AppShell (sidebar), ícones, seletor de agência
│       └── pages/                   # login, cadastro, conta, depósito, saque,
│                                     # transferência, extrato, limite, perfil
├── app_mobile/                       # App mobile — Flutter (Sprint 3)
│   ├── pubspec.yaml
│   └── lib/
│       ├── config/agencias.dart     # espelha agencia/app/config.py (AGENCIAS)
│       ├── models/                  # Conta, LiderInfo, AgenciaStatus, EventoLideranca, OperacaoPendente
│       ├── services/                # api_client, auth, conta, bully, storage (Hive), connectivity
│       ├── providers/                # auth, conta (+ offline-first), fila_pendente, lider
│       ├── screens/                  # login, home, depósito, saque, transferência, painel de liderança
│       └── widgets/
├── evidencias/
│   ├── sprint1/                     # prints + vídeo do Sprint 1, por parte do roteiro
│   ├── sprint2/                     # prints + vídeo do Sprint 2, por parte do roteiro
│   ├── sprint3/                     # prints + vídeo do Sprint 3, por parte do roteiro
│   └── sprint4/                     # prints + vídeo do Sprint 4, por parte do roteiro
├── RESPOSTAS.md                     # respostas conceituais + decisões de design
├── ROTEIRO_SPRINT_1.md              # enunciado original do Sprint 1
├── ROTEIRO_SPRINT_2.md              # enunciado original do Sprint 2
├── ROTEIRO_SPRINT_3.md              # enunciado original do Sprint 3
├── ROTEIRO_SPRINT_4.md              # enunciado original do Sprint 4
└── GUIA_PENDENCIAS_SPRINT4.md       # passo a passo seguido para fechar o Sprint 4 (Docker + LocalStack)
```

---

## Como rodar o projeto

### Pré-requisitos
- Python 3.12+
- Node.js 18+ e npm
- Um broker RabbitMQ — local via Docker, **ou** uma instância gratuita no [CloudAMQP](https://www.cloudamqp.com/) (plano "Little Lemur")

### 1. RabbitMQ

**Opção A — Docker local (desenvolvimento):**
```powershell
docker run -d --name rabbitmq-iceibank -p 5672:5672 -p 15672:15672 rabbitmq:3-management
```
Painel de administração em `http://localhost:15672` (usuário/senha `guest`/`guest`).

**Opção B — CloudAMQP:** crie uma instância gratuita e copie a **AMQP URL** (`amqps://usuario:senha@host.cloudamqp.com/vhost`).

Configure em `agencia/.env` (copie de `agencia/.env.example`):
```
RABBITMQ_URL=amqp://guest:guest@localhost:5672/
```

### 2. Backend — as 3 agências

```powershell
cd agencia
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Abra **3 terminais** e rode um comando em cada, variando `AGENCIA_ID` (o `.env` é lido automaticamente):

```powershell
# Terminal 1
$env:AGENCIA_ID=0
.\.venv\Scripts\python.exe -m app.main

# Terminal 2
$env:AGENCIA_ID=1
.\.venv\Scripts\python.exe -m app.main

# Terminal 3
$env:AGENCIA_ID=2
.\.venv\Scripts\python.exe -m app.main
```

As agências sobem em `http://localhost:4000`, `4001` e `4002`, e cada uma declara a topologia completa do RabbitMQ (exchanges e filas) ao subir.

### 3. Frontend

```powershell
cd frontend
npm install
npm run dev
```

Abra `http://localhost:5173`.

### 4. Linha do tempo unificada

Depois de gerar algumas operações, rode:

```powershell
cd agencia
.\.venv\Scripts\python.exe mesclar_logs.py [--causais]
```

Mostra todos os eventos das 3 agências, ordenados por hora de parede, e os pares de eventos **concorrentes** identificados via relógio vetorial. Com `--causais`, mostra também os pares débito→crédito remoto de cada transferência entre agências, confirmando que nunca aparecem como concorrentes.

### 5. Fila de auditoria (opcional)

```powershell
cd agencia
.\.venv\Scripts\python.exe auditor.py
```

Consumidor independente que escuta todos os eventos publicados por qualquer agência (ver [Funcionalidades adicionais](#funcionalidades-adicionais)).

---

## Endpoints da API

| Método | Rota | Autenticação | Descrição |
|---|---|---|---|
| `POST` | `/auth/login` | — | Login (`id_conta` + `senha`) → retorna JWT |
| `POST` | `/contas` | pública | Cria conta (cadastro) |
| `GET` | `/contas/{id}` | JWT + dono | Consulta saldo |
| `POST` | `/contas/{id}/depositar` | JWT + dono | Depósito |
| `POST` | `/contas/{id}/sacar` | JWT + dono | Saque (respeita limite diário) |
| `POST` | `/transferencias` | JWT (dono da origem) | Sprint 4 - transferência (local ou entre agências) coordenada pela líder via 2PC; síncrona, responde `CONCLUIDA` (200) ou `ABORTADA` (422) |
| `GET` | `/contas/{id}/historico` | JWT + dono | Histórico de eventos da conta (filtros `limit`, `tipo`) |
| `GET` | `/contas/{id}/limite` | JWT + dono | Consulta limite diário |
| `PUT` | `/contas/{id}/limite` | JWT + dono | Atualiza limite diário |
| `GET` | `/contas/{id}/notificacoes` | JWT + dono | Alertas de saldo baixo já recebidos |
| `GET` | `/interno/dlq` | segredo interno | Espia as mensagens na dead-letter queue desta agência |
| `POST` | `/interno/dlq/reprocessar` | segredo interno | Tenta reaplicar as mensagens da DLQ |
| `POST` | `/contas/{id}/sincronizar` | JWT + dono | Sprint 3 - aplica depósito/saque feito offline, ou devolve `409` se o vetor estiver desatualizado |
| `POST` | `/bully/eleicao` | — (ver nota) | Sprint 3 - recebe uma mensagem de eleição de outra agência |
| `POST` | `/bully/coordenador` | — (ver nota) | Sprint 3 - recebe o anúncio de que uma agência se tornou líder |
| `GET` | `/bully/lider` | pública | Sprint 3 - líder atual conhecida por esta agência |
| `POST` | `/bully/eleicao/forcar` | pública | Sprint 3, extra - dispara uma nova eleição manualmente |
| `GET` | `/bully/agencias-ativas` | pública | Sprint 3, extra - quais das 3 agências estão respondendo agora |
| `GET` | `/bully/historico` | pública | Sprint 3, extra - histórico de eventos e trocas de liderança |
| `POST` | `/2pc/preparar` | segredo interno | Sprint 4 - fase 1: outra agência pergunta "pode se comprometer com esta operação?" |
| `POST` | `/2pc/decidir` | segredo interno | Sprint 4 - fase 2: o coordenador comunica COMMIT/ABORT |
| `POST` | `/2pc/coordenar` | segredo interno | Sprint 4 - outra agência pede para esta (a líder) coordenar uma transferência |
| `GET` | `/2pc/status/{tx_id}` | segredo interno | Sprint 4 - um participante em dúvida consulta a decisão de uma transação |
| `GET` | `/2pc/transacoes` | segredo interno | Sprint 4 - estado de todas as coordenações/participações conhecidas por esta agência |

Todas as rotas com `{id}` aplicam o guard de particionamento (`id % 3` precisa bater com a agência) e retornam erros no formato `{"erro": "..."}`. A rota `POST /contas/{id}/creditar-remoto` do Sprint 1 foi **removida** — o crédito remoto entre agências agora é feito pelo 2PC (Sprint 4). `POST /bully/eleicao` e `POST /bully/coordenador`, públicas até o Sprint 3, agora também exigem o segredo interno.

---

## Relógio vetorial

Implementado em `agencia/app/services/relogio_vetorial.py`, substituindo o relógio de Lamport do Sprint 1. Um vetor de contadores, uma posição por agência, com três regras:

1. **Evento local** → incrementa a própria posição.
2. **Ao enviar** uma mensagem → incrementa a própria posição e anexa o vetor inteiro.
3. **Ao receber** um vetor `V` → `vetor[i] = max(vetor[i], V[i])` para cada posição `i`, depois incrementa a própria posição.

Comparando dois vetores posição a posição (`comparar_vetores`), dá para determinar com certeza se um evento aconteceu **antes** do outro, ou se são **concorrentes** (nenhum domina o outro em todas as posições) — algo que o relógio de Lamport, sozinho, não garantia (dois timestamps escalares diferentes podiam ser causais ou apenas coincidência). Cada evento é gravado em `agencia/data/eventos-agencia-{N}.jsonl` com `timestamp_vetorial` (lista) e `hora_parede` (só para comparação). O `mesclar_logs.py` usa essa comparação para listar, de forma automática, todos os pares de eventos comprovadamente concorrentes entre agências diferentes.

---

## Mensageria (RabbitMQ)

```
exchange topic "iceibank.eventos"
  agencia.N.creditar     -> fila-agencia-N               (crédito remoto)
  agencia.N.confirmacao  -> fila-confirmacoes-agencia-N   (confirmação de entrega)
  alerta.saldo_baixo.N   -> fila-alertas-agencia-N        (notificação de saldo baixo)
  #                      -> fila-auditoria                (fila de auditoria)
exchange topic "iceibank.dlx"
  agencia.N.morta        -> dlq-agencia-N                 (dead-letter)
```

Toda agência declara essa topologia inteira (as 3 agências, não só a própria) ao subir — a operação é idempotente e garante que uma mensagem publicada para uma agência que ainda não subiu (ou que caiu) fique retida em vez de ser descartada. O publisher usa *publisher confirms* + `mandatory=True` (uma publicação só é considerada bem-sucedida quando o broker confirma que a mensagem foi roteada); os consumidores rodam em threads próprias, com `prefetch=1` e ack manual.

---

## Eleição de líder (Bully)

Implementado em `agencia/app/services/bully_service.py` (classe `ServicoBully`), seguindo o algoritmo de Bully (GARCIA-MOLINA, 1982): a agência de **maior ID** entre as ativas sempre vence.

- **Eleição**: uma agência que não conhece a líder (ou percebeu que ela caiu) envia `POST /bully/eleicao` para todas as agências de ID maior. Se nenhuma responder, ela mesma se torna líder (`TORNOU_LIDER`) e anuncia via `POST /bully/coordenador` às demais. Se alguma de ID maior responder, é essa quem conduz a eleição.
- **Ao receber uma eleição** de alguém com ID menor, a agência responde (confirmando que está viva) e dispara a própria eleição numa thread separada — afinal, ela também é candidata.
- **Heartbeat**: a cada `ICEI_BULLY_HEARTBEAT_INTERVALO` segundos (padrão 3s), cada agência que não é a líder consulta `GET /bully/lider` na líder conhecida; se ela não responder, registra `LIDER_NAO_RESPONDEU`, esquece a líder e inicia uma nova eleição — sem intervenção manual.
- **Timeout** de cada chamada HTTP entre agências: `ICEI_BULLY_TIMEOUT_HTTP` segundos (padrão 1s).
- Todo o estado do líder (`lider_atual`, `eleicao_em_andamento`) vive atrás de um lock **próprio** do `ServicoBully`, separado de `app.state.lock` — o Bully nunca toca em contas, e os controllers de conta nunca tocam no estado do líder, então os dois locks nunca precisam ser aninhados (evita deadlock).
- As rotas `/bully/eleicao` e `/bully/coordenador` são **propositalmente públicas** (sem JWT nem segredo interno) — réplica fiel do código de referência do roteiro, que usa isso como ponto de discussão sobre segurança (ver [`RESPOSTAS.md`](RESPOSTAS.md)).
- A líder eleita é, por ora, só informativa — nenhuma operação bancária é coordenada por ela ainda (isso é o Sprint 4).
- `historico_lideranca.py` (script standalone, raiz de `agencia/`) reconstrói a linha do tempo de eventos de eleição e de trocas de liderança a partir dos `.jsonl` das 3 agências — mesma lógica exposta também em `GET /bully/historico`.

**Funcionalidades adicionais do Sprint 3** relacionadas ao Bully: eleição sob demanda (`POST /bully/eleicao/forcar`), indicador de agências ativas (`GET /bully/agencias-ativas`) e histórico de líderes na tela do app (consumindo `GET /bully/historico`) — ver [Funcionalidades adicionais](#funcionalidades-adicionais).

---

## App mobile (Flutter)

Primeiro cliente mobile do projeto (`app_mobile/`), reaproveitando a mesma API REST que o frontend web já consome. Fluxo bancário completo (login JWT, saldo, depósito, saque, transferência local/entre agências) + um painel de liderança que consulta `GET /bully/lider` periodicamente (a cada 5s), com fallback sequencial pelas 3 agências conhecidas se a consultada não responder — mais os 3 extras do Bully (botão de eleição sob demanda, indicador de agências ativas, histórico de líderes).

Arquitetura: `provider` (`ChangeNotifier`) para estado — `AuthProvider` espelha `frontend/src/context/AuthContext.jsx`; `ContaProvider` cobre o fluxo bancário e o lado otimista do offline-first; `FilaPendenteProvider` sincroniza a fila pendente ao reconectar; `LiderProvider` cuida do painel de liderança. Ver [`app_mobile/README.md`](app_mobile/README.md) para como rodar localmente. Já validado de ponta a ponta num emulador Android real (login JWT, depósito, painel de liderança, failover ao vivo e o ciclo offline completo — fila pendente, conflito 409 e sincronização automática); ver a nota de transparência do Sprint 3 em [`RESPOSTAS.md`](RESPOSTAS.md) e as evidências em [`evidencias/sprint3/`](evidencias/sprint3/).

---

## Sincronização offline-first

O endpoint `POST /contas/{id}/sincronizar` (Sprint 3, Parte E) usa o **relógio vetorial** do Sprint 2 para um propósito novo: não ordenar eventos entre agências, mas detectar se uma operação feita offline pelo app ainda é segura de aplicar.

1. Toda consulta de saldo (`GET /contas/{id}`) agora devolve também `vetor_atual` — o app guarda esse vetor junto com o saldo em cache.
2. Ao sincronizar uma operação pendente (depósito ou saque feito offline), o app envia esse `vetor_conhecido` de volta.
3. A agência compara (`comparar_vetores`, já existente desde o Sprint 2) o vetor conhecido com o vetor atual: se forem **iguais**, nada mudou — aplica a operação normalmente. Se o vetor atual avançou, algo aconteceu na agência enquanto o app estava offline — a agência recusa aplicar cegamente e devolve `409` com `{erro, vetor_conhecido, vetor_atual, conta_atual}`.
4. A agência **não** tenta resolver o conflito sozinha — devolve o estado atual e deixa a decisão para quem chamou. O app (ver `FilaPendenteProvider`) descarta a operação conflitante e avisa a pessoa usuária de forma visível, em vez de tentar de novo automaticamente ou escondido.

Transferência fica fora do escopo deste endpoint — o próprio roteiro deixa isso como extensão opcional, e o app não enfileira transferências offline (elas sempre exigem conexão).

---

## Autenticação (JWT)

- **Credencial**: `id_conta` + `senha` — a própria conta é a identidade, sem um cadastro de usuário separado.
- **Token**: HS256, expira em 30 minutos.
- **Autorização por dono**: uma conta só pode operar nela mesma; numa transferência, o token precisa ser dono da conta de **origem** (mas pode enviar para qualquer destino).
- **`POST /contas` é público**, mesmo com JWT ativo — decisão deliberada para evitar um paradoxo de bootstrap (não existe token antes de existir a primeira conta). Justificado em detalhe no [`RESPOSTAS.md`](RESPOSTAS.md).
- **Rotas `/interno/*`** (DLQ) usam um segredo compartilhado (`X-Internal-Secret`), não o JWT do usuário — é um domínio de confiança diferente (operação administrativa, não uma ação de uma conta).
- O consumidor de mensagens do RabbitMQ **não** verifica JWT (não há como um token HTTP viajar numa mensagem AMQP) — a discussão sobre essa superfície de confiança está no [`RESPOSTAS.md`](RESPOSTAS.md).

---

## Funcionalidades adicionais

**Sprint 1:**
1. **Histórico de transações por conta** (`GET /contas/{id}/historico`) — reaproveita o próprio log de eventos, com filtros opcionais de tipo e quantidade.
2. **Limite diário configurável de saque/transferência** — cada conta tem um limite diário, configurável pelo dono, que acumula o uso ao longo do dia.

**Sprint 2** (descritas em detalhe no [`RESPOSTAS.md`](RESPOSTAS.md)):
3. **Dead-letter queue** — créditos remotos que falham (conta não encontrada) vão para uma DLQ por agência, inspecionável e reprocessável via `/interno/dlq`.
4. **Confirmação de entrega** — a agência de destino confirma de volta o resultado do crédito; a origem atualiza o status da transferência e o frontend acompanha isso com polling.
5. **Fila de auditoria** — um consumidor independente (`auditor.py`) escuta tudo que é publicado, de qualquer agência, sem acoplamento com elas.
6. **Notificação de saldo baixo** — alerta publicado (e consumido) quando o saldo de uma conta cruza um limite configurável.

**Sprint 3** (descritas em detalhe no [`RESPOSTAS.md`](RESPOSTAS.md)):
7. **Eleição sob demanda** — `POST /bully/eleicao/forcar` (e um botão no app) para disparar uma nova eleição manualmente, útil para demonstração.
8. **Indicador de agências ativas** — `GET /bully/agencias-ativas` mostra quais das 3 agências estão respondendo agora, não só quem é a líder.
9. **Histórico de líderes na tela** — o app consome `GET /bully/historico` e exibe as últimas trocas de liderança, além da líder atual.
10. **Timeout configurável** — `ICEI_BULLY_TIMEOUT_HTTP` e `ICEI_BULLY_HEARTBEAT_INTERVALO`, lidos de variável de ambiente em vez de fixos no código.

---

## Frontend

Aplicação React com:
- **Login e cadastro** de conta, com seletor da agência de entrada.
- **Dashboard** com saldo (opção de ocultar/mostrar), aviso de saldo baixo e ações rápidas.
- **Transferência** com acompanhamento de status (publicada → aguardando confirmação → confirmada/falhou) via polling.
- **Extrato** estilizado como lista de transações, mostrando o **vetor** de cada evento.
- **Limite diário** com barra de progresso do uso do dia.
- **Perfil** com o resumo dos dados da conta.
- Tratamento visível de todo erro retornado pela API (nunca só no console).

---

## Limitação conhecida (e proposital)

A mensageria durável resolveu o problema de **entrega** do Sprint 1 (uma mensagem publicada para uma agência fora do ar não se perde mais — fica retida na fila até ela voltar). Mas como as contas ainda vivem só em memória (sem persistência em disco/banco), se a agência de destino **reiniciar** antes de consumir a mensagem, a conta que deveria receber o crédito deixa de existir — a mensagem chega, mas não encontra onde aplicar o valor. Esse cenário exato foi reproduzido: a mensagem cai na dead-letter queue (`CREDITO_REMOTO_FALHOU` + confirmação de falha para a origem), e só é resolvida recriando a conta e reprocessando a DLQ manualmente (`POST /interno/dlq/reprocessar`). Ou seja: resolvemos a confiabilidade da **entrega**, mas não a persistência do **estado** — isso continua em aberto até uma solução de armazenamento durável e, para atomicidade completa entre débito e crédito mesmo sob falha, uma transação distribuída de verdade (2PC/Saga), assunto do **Sprint 4**.

---

## Evidências e vídeo de apresentação

Todas as evidências de teste (prints com timestamp real e o vídeo de apresentação) estão em `evidencias/`, organizadas por sprint e por parte do roteiro:

```
evidencias/
├── sprint1/
│   ├── apresentacao-sprint1.mp4     # vídeo de apresentação (via Git LFS)
│   ├── parte-c-contas/
│   ├── parte-d-transferencias/
│   ├── parte-e-linha-do-tempo/
│   ├── parte-f-auth/
│   ├── parte-g-frontend/
│   ├── extra-historico/
│   └── extra-limite/
├── sprint2/
│   ├── apresentacao-sprint2.mp4     # vídeo de apresentação (via Git LFS)
│   ├── parte-a-rabbitmq/
│   ├── parte-c-mensageria/
│   ├── parte-d-linha-do-tempo/
│   ├── extra-dlq/
│   ├── extra-confirmacao/
│   ├── extra-auditoria/
│   └── extra-saldo-baixo/
├── sprint3/
│   ├── ROTEIRO_VIDEO_SPRINT3.md
│   ├── apresentacao-sprint3.mp4     # vídeo de apresentação (via Git LFS)
│   ├── parte-a-bully/
│   ├── parte-b-heartbeat/
│   ├── parte-c-historico-lideranca/
│   ├── parte-d-app-flutter/
│   ├── parte-e-sincronizacao/
│   ├── parte-f-offline-first/
│   ├── extra-eleicao-sob-demanda/
│   ├── extra-agencias-ativas/
│   └── extra-historico-lideres/
└── sprint4/
    ├── apresentacao-sprint4.mp4     # vídeo de apresentação (via Git LFS)
    ├── parte-a-persistencia/        # compose up, volume persistente, rota interna protegida
    ├── parte-c-coordenador/         # 2PC commit e abort
    ├── parte-d-testes-de-falha/     # participante/coordenador caindo, bloqueio do 2PC
    ├── parte-e-observabilidade/     # transacoes.py
    ├── parte-f-nuvem/               # LocalStack: saúde, S3/DynamoDB, API Gateway, nuvem fora do ar
    ├── extra-testes-automatizados-2pc/
    └── extra-timeout-participante-fora-do-ar/
```

> Vídeos são versionados via **Git LFS** — rode `git lfs pull` após clonar se não baixarem automaticamente.

---

## Documentação de decisões e respostas

Todas as perguntas conceituais dos quatro roteiros (relógio de Lamport e vetorial, transferências, mensageria, linha do tempo, JWT, frontend, eleição de líder, app Flutter, sincronização offline-first, persistência, 2PC, recuperação de falhas, LocalStack) e as justificativas de design estão respondidas em detalhe em [`RESPOSTAS.md`](RESPOSTAS.md), incluindo a declaração de uso de IA de cada sprint.

---

## Roadmap

Os 4 sprints planejados para o projeto estão concluídos, incluindo a validação completa do Sprint 4 contra Docker e LocalStack reais (ver a nota de transparência na seção "Sprint 4" do [`RESPOSTAS.md`](RESPOSTAS.md) e o histórico em [`GUIA_PENDENCIAS_SPRINT4.md`](GUIA_PENDENCIAS_SPRINT4.md)). Falta apenas o vídeo de apresentação.
