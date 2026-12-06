# Roteiro do vídeo de apresentação — ICEIBank Sprint 4
### Na tela: o PowerShell (vários terminais/abas) e, quando fizer sentido, o Docker Desktop (aba Containers) só para mostrar os 4 containers no ar de relance. Nenhum código precisa aparecer - tudo que é implementação você **explica falando**, apontando os logs e as respostas da API.

Duração alvo: **10–12 minutos** (validado com a narração real: ~7,9 min de fala com a voz "Microsoft Daniel" em Rate 2, mais o tempo de comandos/esperas que ficam visíveis no vídeo - o resto é cortado com o botão de pausa). Grave com o **OBS Studio** (o mesmo já usado no Sprint 3), usando o botão **Pausar gravação** nos pontos marcados com ⏸, sempre que for trocar variável de ambiente, recriar um container ou esperar alguns segundos sem nada novo para mostrar.

Os blocos 7 (bloqueio) e 10/11 (nuvem local) são **obrigatórios e não podem ser cortados** - são o cenário mais importante da Parte D e o critério de maior peso (4 pontos) da rubrica. Se faltar tempo, encurte a narração dos blocos 5/6 (eles repetem a mesma mecânica do bloco 4 com uma variação pequena) em vez de pular algum.

---

## Antes de gravar (fora da câmera)

**1. Estado limpo.** Na pasta do projeto:
```powershell
cd C:\dev\ICEIBank
docker compose down
docker compose up --build -d
docker compose --profile nuvem up -d localstack
docker compose ps
```
Confirme as 4 linhas (`agencia-0`, `agencia-1`, `agencia-2`, `rabbitmq`) como `running`/`healthy`, e o `localstack` separado.

**2. Reinicialize a nuvem local** (o LocalStack não persiste nada entre subidas):
```powershell
MSYS_NO_PATHCONV=1 docker compose exec localstack bash /scripts/init.sh
```
Guarde o `API_ID` que aparece no final (vai usar no bloco 10).

**3. Crie as duas contas de teste:**
```powershell
Invoke-RestMethod -Uri "http://localhost:4000/contas" -Method Post -ContentType "application/json" -Body '{"id":0,"nome_aluno":"Ana","senha":"1234","saldo_inicial":1000}'
Invoke-RestMethod -Uri "http://localhost:4001/contas" -Method Post -ContentType "application/json" -Body '{"id":1,"nome_aluno":"Bia","senha":"1234","saldo_inicial":500}'
```

| Conta | Agência | Saldo inicial | Para quê |
|---|---|---|---|
| 0 (Ana) | 0 (porta 4000) | R$ 1000 | origem de quase todas as transferências da demo |
| 1 (Bia) | 1 (porta 4001) | R$ 500 | destino |

Senha das duas: `1234`.

**4. Tenha à mão, em um bloco de notas ou outra aba:** o valor do seu `ICEI_INTERNAL_SECRET` (está no `.env` - **não mostre o arquivo `.env` na tela**, só copie o valor dele para colar no comando do bloco 3).

**5. Janelas:** deixe pelo menos 2 abas de PowerShell abertas lado a lado - uma para rodar comandos (`Invoke-RestMethod`), outra livre para `docker compose logs` a qualquer momento. Zoom da fonte do terminal em um tamanho legível em vídeo (14-16pt).

**6. Teste os dois comandos que exigem o botão ⏸ antes de começar** (seção 3 do `GUIA_PENDENCIAS_SPRINT4.md` tem o passo a passo completo de cada cenário de falha), para não travar ao vivo.

---

## Bloco 1 — Introdução (30s)

**FAÇA:** Terminal parado, mostrando `docker compose ps` com os 4 containers no ar.

**FALE:** "Oi, eu sou [seu nome], e este é o Sprint 4 do ICEIBank. Até aqui cada agência cuidava só da própria conta. Agora elas coordenam de verdade uma transação que mexe em duas agências ao mesmo tempo, usando Two-Phase Commit - e tudo isso rodando em containers Docker de verdade, persistindo em disco, com uma nuvem local via LocalStack publicando comprovantes."

---

## Bloco 2 — Persistência, containers e rotas internas (2 min)

**FAÇA:** Mostre `docker compose ps` (os 4 containers, com `healthy`/`running`).

**FALE:** "As 3 agências e o RabbitMQ sobem com `docker compose up --build`, cada uma com seu próprio volume nomeado - é aí que o estado da conta fica gravado em disco, não só em memória."

**FAÇA:** Reinicie uma agência e mostre o saldo intacto:
```powershell
docker compose restart agencia-0
$token = (Invoke-RestMethod -Uri "http://localhost:4000/auth/login" -Method Post -ContentType "application/json" -Body '{"id_conta":0,"senha":"1234"}').access_token
Invoke-RestMethod -Uri "http://localhost:4000/contas/0" -Method Get -Headers @{ Authorization = "Bearer $token" }
```

**FALE:** "O container reiniciou do zero, mas o saldo de R$ 1000 continua lá - a escrita em disco é atômica, com `fsync` e `rename`, então mesmo se o processo morresse no meio de uma escrita, nunca ficaria um arquivo corrompido."

**FAÇA:** Mostre a rota interna recusando sem o token e aceitando com ele:
```powershell
Invoke-RestMethod -Uri "http://localhost:4000/2pc/transacoes" -Method Get
Invoke-RestMethod -Uri "http://localhost:4000/2pc/transacoes" -Method Get -Headers @{ "X-Internal-Secret" = "<o valor do seu ICEI_INTERNAL_SECRET>" }
```

**FALE:** "Essas são as rotas usadas só entre agências, nunca pelo cliente final - por isso ficam atrás de um segredo compartilhado. Só `/bully/lider` continua pública, de propósito, porque o Sprint 3 pede isso."

---

## Bloco 3 — 2PC: uma transferência com sucesso e uma abortada (2,5 min)

**FALE:** "Agora o coração do sprint: a transferência entre agências usa duas fases - primeiro todo mundo vota, só depois alguém decide."

**FAÇA:** Transfira entre agências e mostre os logs:
```powershell
Invoke-RestMethod -Uri "http://localhost:4000/transferencias" -Method Post -ContentType "application/json" -Headers @{ Authorization = "Bearer $token" } -Body '{"id_origem":0,"id_destino":1,"valor":100}'
docker compose logs --tail=20 agencia-0 agencia-1 agencia-2
```

**FALE:** "No log: `2PC_PREPARAR_ENVIADO` para os dois lados, cada um responde `2PC_VOTO_SIM` depois de reservar o valor, o coordenador - que é sempre a líder do Bully, hoje a agência 2 - grava `2PC_DECISAO_COMMIT` em disco antes de avisar qualquer um, e só depois os dois aplicam de verdade."

**FAÇA:** Repita com um valor maior que o saldo disponível:
```powershell
Invoke-RestMethod -Uri "http://localhost:4000/transferencias" -Method Post -ContentType "application/json" -Headers @{ Authorization = "Bearer $token" } -Body '{"id_origem":0,"id_destino":1,"valor":999999}'
```

**FALE:** "Saldo insuficiente: um erro 422, e nenhum resíduo - a conta 0 não fica com nada reservado por engano."

---

## Bloco 4 — Cenário 1: participante parado de verdade, e um bug real encontrado (2,5 min) — ponto de pausa

**FALE:** "Os próximos blocos são os 5 cenários de falha que o roteiro pede. Primeiro: o que acontece se eu parar o container de uma agência de verdade, antes mesmo de a transferência começar?"

**FAÇA (⏸ PAUSAR):**
```powershell
docker compose stop agencia-1
```
**▶ Retome.**

**FAÇA:** Tente transferir para a conta 1 e cronometre:
```powershell
$sw = [System.Diagnostics.Stopwatch]::StartNew()
try {
    Invoke-RestMethod -Uri "http://localhost:4000/transferencias" -Method Post -ContentType "application/json" -Headers @{ Authorization = "Bearer $token" } -Body '{"id_origem":0,"id_destino":1,"valor":15}'
} catch {
    $sw.Stop(); Write-Host "Status:" $_.Exception.Response.StatusCode.value__; Write-Host $_.ErrorDetails.Message
    Write-Host ("Tempo: {0} ms" -f $sw.ElapsedMilliseconds)
}
```

**FALE:** "422, agência não respondeu a tempo, em uns 4 segundos. Vale contar: na validação contra Docker de verdade, isso inicialmente demorava de 4 a **12 segundos**, bem mais que os 2 segundos configurados - porque quando o container para, o DNS interno do Docker para de resolver o nome dele, e essa falha de resolução de nome não era limitada pelo timeout do `httpx`. Corrigi isso rodando a chamada numa thread separada e impondo o prazo de fora, pelo relógio de parede - um bug real que só aparece contra infraestrutura real, nunca contra mock."

**FAÇA:** Confirme o saldo intacto:
```powershell
Invoke-RestMethod -Uri "http://localhost:4000/contas/0" -Method Get -Headers @{ Authorization = "Bearer $token" } | Format-List
```

**FAÇA (⏸ PAUSAR):**
```powershell
docker compose start agencia-1
```
**▶ Retome.**

---

## Bloco 5 — Cenário 2: participante cai depois de votar (1,5 min) — ponto de pausa

**FAÇA (⏸ PAUSAR):**
```powershell
$env:FALHA_2PC_0 = "participante-apos-votar"
docker compose up -d --force-recreate agencia-0
```
**▶ Retome.**

**FAÇA:** Transfira de novo (conta 0 → conta 1) e mostre os logs.

**FALE:** "A agência 0 vota SIM e cai de propósito antes de responder. O `restart: on-failure` do Docker sobe ela nos segundos seguintes; ao voltar, em vez de ficar em dúvida para sempre, ela pergunta ao coordenador o que foi decidido - `2PC_RESOLVIDA_POR_CONSULTA` - e aplica sozinha. Nenhuma reserva fica presa."

**FAÇA (⏸ PAUSAR):**
```powershell
Remove-Item Env:FALHA_2PC_0
MSYS_NO_PATHCONV=1 docker compose exec agencia-0 rm -f /dados/falha-*.consumida
docker compose up -d --force-recreate agencia-0
```
**▶ Retome.**

---

## Bloco 6 — Cenário 3: coordenador cai antes de decidir (1,5 min) — ponto de pausa

**FAÇA (⏸ PAUSAR):**
```powershell
$env:FALHA_2PC_2 = "coordenador-antes-de-decidir"
docker compose up -d --force-recreate agencia-2
```
**▶ Retome.**

**FAÇA:** Transfira de novo e mostre o saldo da conta 0 com `reservado > 0` enquanto a agência 2 ainda está caindo/voltando.

**FALE:** "Desta vez quem cai é a própria coordenadora, antes de gravar qualquer decisão. Os dois participantes, que já tinham votado SIM, ficam com o dinheiro reservado até ela voltar. Ao reiniciar, como não existe nenhuma decisão gravada em disco, ela presume ABORT - a regra clássica do 2PC: na dúvida depois de votar mas sem decisão gravada, aborta."

**FAÇA (⏸ PAUSAR):**
```powershell
Remove-Item Env:FALHA_2PC_2
MSYS_NO_PATHCONV=1 docker compose exec agencia-2 rm -f /dados/falha-*.consumida
docker compose up -d --force-recreate agencia-2
```
**▶ Retome.**

---

## Bloco 7 — Cenário 4: coordenador cai DEPOIS de decidir COMMIT (2 min) — ponto de pausa

**FALE:** "Esse é o cenário que mostra por que a ordem 'grava antes de responder' importa de verdade."

**FAÇA (⏸ PAUSAR):**
```powershell
$env:FALHA_2PC_2 = "coordenador-apos-decidir"
docker compose up -d --force-recreate agencia-2
```
**▶ Retome.**

**FAÇA:** Transfira (ex.: R$ 25) - o cliente deve receber um erro 503 "Coordenador indisponível".

**FALE:** "O cliente recebeu um erro na hora - mas a decisão de COMMIT já estava gravada em disco antes da coordenadora cair, só não deu tempo de avisar os participantes. Ao reiniciar..."

**FAÇA:** Espere alguns segundos e confira o saldo das duas contas - a transferência se completou de verdade, apesar do erro visto pelo cliente.

**FALE:** "A transferência se completa sozinha, em segundo plano, porque a decisão gravada antes de comunicar nunca se perde - mesmo que o cliente tenha visto um erro. Isso é intencional, e é uma das perguntas do roteiro: o cliente pode ter recebido um erro falso-negativo, e isso é aceitável para um banco? Essa discussão está no RESPOSTAS.md."

**FAÇA (⏸ PAUSAR):**
```powershell
Remove-Item Env:FALHA_2PC_2
MSYS_NO_PATHCONV=1 docker compose exec agencia-2 rm -f /dados/falha-*.consumida
docker compose up -d --force-recreate agencia-2
```
**▶ Retome.**

---

## Bloco 8 — O bloqueio do 2PC (2,5 min) — OBRIGATÓRIO, não pule

**FALE:** "Este é o cenário mais importante da Parte D: o que acontece se a coordenadora cair e eu **não deixar** o Docker reiniciar ela sozinha?"

**FAÇA (⏸ PAUSAR):**
```powershell
$env:FALHA_2PC_2 = "coordenador-antes-de-decidir"
docker compose up -d --force-recreate agencia-2
docker compose stop agencia-2
```
**▶ Retome.**

**FAÇA:** Espere ~10s e confirme que o dinheiro continua preso:
```powershell
Invoke-RestMethod -Uri "http://localhost:4000/contas/0" -Method Get -Headers @{ Authorization = "Bearer $token" } | Format-List
```

**FAÇA:** Tente sacar o valor reservado (deve dar 422):
```powershell
Invoke-RestMethod -Uri "http://localhost:4000/contas/0/sacar" -Method Post -ContentType "application/json" -Headers @{ Authorization = "Bearer $token" } -Body '{"valor":700}'
```

**FAÇA:** Mostre o log dos participantes:
```powershell
docker compose logs --tail=15 agencia-0 agencia-1 | Select-String "BLOQUEADA_AGUARDANDO_COORDENADOR"
```

**FALE:** "Isso é o bloqueio - a propriedade conhecida e inevitável do 2PC: enquanto a coordenadora não volta, ninguém mais sabe se foi COMMIT ou ABORT, e o dinheiro fica reservado. Não é um bug, é uma limitação do próprio protocolo - por isso ele se chama 'blocking commit protocol' na literatura."

**FAÇA (⏸ PAUSAR):**
```powershell
docker compose start agencia-2
```
**▶ Retome.**

**FAÇA:** Confirme que o bloqueio terminou sozinho (saldo sem reserva de novo).

**FALE:** "Assim que ela volta, o bloqueio acaba sozinho - sem eu precisar fazer mais nada."

**FAÇA (⏸ PAUSAR):**
```powershell
Remove-Item Env:FALHA_2PC_2
MSYS_NO_PATHCONV=1 docker compose exec agencia-2 rm -f /dados/falha-*.consumida
docker compose up -d --force-recreate agencia-2
```
**▶ Retome.**

---

## Bloco 9 — Observabilidade: o script de transações (1,5 min)

**FAÇA:**
```powershell
docker compose exec agencia-0 python transacoes.py
```

**FALE:** "Esse script lê os logs com relógio vetorial das 3 agências e reconstrói a visão de cada coordenação e participação 2PC - dá para ver o estado final de cada transação (COMMITADO ou ABORTADO) sem precisar vasculhar logs crus de 3 containers na mão."

---

## Bloco 10 — Nuvem local: LocalStack, SNS, SQS, Lambda, S3 e DynamoDB (2,5 min)

**FAÇA:**
```powershell
Invoke-RestMethod -Uri "http://localhost:4566/_localstack/health"
```

**FALE:** "O LocalStack emula a AWS inteira localmente. Quando uma transação termina com COMMIT, a coordenadora publica um evento num tópico SNS."

**FAÇA:** Transfira de novo (gera um novo evento) e mostre o comprovante gerado:
```powershell
docker compose exec localstack awslocal s3 ls s3://iceibank-comprovantes/comprovantes/
docker compose exec localstack awslocal dynamodb scan --table-name comprovantes
```

**FALE:** "Esse tópico alimenta uma fila SQS, que dispara uma função Lambda - `gerar-comprovante` - que grava o comprovante no S3 e também indexa num DynamoDB, para consulta rápida por `tx_id`."

**FAÇA:** Consulte o comprovante pela segunda Lambda, via API Gateway:
```powershell
Invoke-RestMethod -Uri "http://localhost:4566/restapis/<API_ID>/dev/_user_request_/comprovantes/<tx_id>"
```

**FALE:** "Essa é a segunda função: `consultar-comprovante`, exposta por uma API própria no API Gateway, lendo direto do DynamoDB."

---

## Bloco 11 — A nuvem fora do caminho crítico (1,5 min) — OBRIGATÓRIO, não pule

**FALE:** "Última peça importante: o que acontece se essa nuvem inteira estiver fora do ar?"

**FAÇA (⏸ PAUSAR):**
```powershell
docker compose stop localstack
```
**▶ Retome.**

**FAÇA:** Transfira de novo e cronometre - deve concluir normalmente, rápido:
```powershell
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$r = Invoke-RestMethod -Uri "http://localhost:4000/transferencias" -Method Post -ContentType "application/json" -Headers @{ Authorization = "Bearer $token" } -Body '{"id_origem":0,"id_destino":1,"valor":10}'
$sw.Stop(); $r; Write-Host ("Tempo: {0} ms" -f $sw.ElapsedMilliseconds)
```

**FAÇA:** Mostre o log do coordenador:
```powershell
docker compose logs --tail=10 agencia-2 | Select-String $r.tx_id
```

**FALE:** "A transferência terminou em menos de 100ms, mesmo com a nuvem inteira fora do ar - aparece `NUVEM_PUBLICACAO_FALHOU` no log, mas isso nunca bloqueou o cliente. Vale contar outro bug real que encontrei nessa validação: antes da correção, essa chamada ao SNS era síncrona e **sem timeout curto**, então cada transferência chegava a levar 24 segundos esperando o SDK da AWS desistir - corrigi movendo a publicação para uma thread em segundo plano, com timeout agressivo e sem retry, porque um best-effort não deveria herdar os retries padrão do SDK."

**FAÇA (⏸ PAUSAR):**
```powershell
docker compose --profile nuvem up -d localstack
MSYS_NO_PATHCONV=1 docker compose exec localstack bash /scripts/init.sh
```
**▶ Retome.**

---

## Bloco 12 — Funcionalidade adicional: testes automatizados do 2PC (1 min)

**FAÇA:**
```powershell
cd agencia
python -m unittest discover -s tests -v
```

**FALE:** "A funcionalidade adicional deste sprint são os testes automatizados do participante e do coordenador - 17 casos cobrindo voto, idempotência, resolução de dúvida e aborto presumido, com mocks, sem precisar de Docker. 44 testes no total do projeto, todos passando em menos de 6 segundos - é o que garante, de forma rápida e repetível, que essas invariantes continuam valendo a cada mudança futura, sem depender de alguém lembrar de reproduzir os 5 cenários de falha manualmente."

---

## Bloco 13 — Decisões de projeto e encerramento (1,5 min)

**FALE** (com um terminal parado na tela):
- "O coordenador 2PC é sempre a líder eleita pelo algoritmo de Bully do Sprint 3 - a integração entre os dois sprints é real, não só decorativa."
- "Encontrei e corrigi três bugs reais nessa validação contra infraestrutura de verdade, que nenhum teste com mock pegava: a publicação síncrona na nuvem travando a transferência, um erro 502 na consulta de comprovante por causa de como o DynamoDB devolve números, e o timeout de rede não cobrindo falha de DNS quando um container para de vez. Os três estão documentados no RESPOSTAS.md."
- "O LocalStack não mantém nada entre reinícios nesta configuração - por isso o `init.sh` recria os recursos toda vez; isso também é por que o comprovante de uma transferência decidida com a nuvem fora do ar nunca aparece depois, sem um padrão outbox."
- "Tudo dos Sprints 1, 2 e 3 continua funcionando sem regressão: JWT, frontend web, mensageria com RabbitMQ, o algoritmo de Bully e o app Flutter."

**FALE (encerramento):** "Isso cobre persistência durável, o 2PC completo com participante e coordenador, os 5 cenários de falha incluindo o bloqueio, observabilidade e a nuvem local inteira com LocalStack. Obrigado!"

**FAÇA:** Pare a gravação.

---

## Checklist rápido

- [ ] `docker compose up --build` do zero, 3 agências + RabbitMQ no ar
- [ ] Persistência: agência reiniciada, saldo intacto
- [ ] Rota interna recusando sem token (401) e aceitando com ele (200)
- [ ] 2PC commit: transferência concluída, logs com as duas fases
- [ ] 2PC abort: saldo insuficiente, sem resíduo
- [ ] Cenário 1: participante parado de verdade (`docker compose stop`), menção ao bug de DNS/timeout corrigido
- [ ] Cenário 2: participante cai depois de votar, resolve sozinho ao voltar
- [ ] Cenário 3: coordenador cai antes de decidir, aborto presumido
- [ ] Cenário 4: coordenador cai depois de decidir COMMIT, decisão nunca se perde
- [ ] Cenário 5 (bloqueio): dinheiro preso enquanto o coordenador está fora do ar de propósito - **não pular**
- [ ] `transacoes.py` mostrando o estado das transações via relógio vetorial
- [ ] LocalStack: SNS → SQS → Lambda → S3 + DynamoDB, e a segunda Lambda de consulta via API Gateway
- [ ] Nuvem fora do ar: transferência concluindo normalmente, menção ao bug de publicação síncrona corrigido - **não pular**
- [ ] Testes automatizados do 2PC rodando e passando (funcionalidade adicional)
- [ ] Decisões de projeto e os 3 bugs reais encontrados, explicados
