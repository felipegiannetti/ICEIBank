# Guia passo a passo — o que falta para fechar a Sprint 4

> **Concluído.** Todo este guia foi executado numa sessão posterior, já com Docker Desktop e uma conta LocalStack disponíveis: os 13 prints da seção 4.2 estão em `evidencias/sprint4/`, e a nota de transparência no topo da seção "Sprint 4" do `RESPOSTAS.md` documenta o que foi validado (incluindo dois bugs reais encontrados e corrigidos nessa execução). Este guia fica mantido como registro do passo a passo seguido.

Todo o código do Sprint 4 já está pronto e commitado: persistência durável (`agencia/app/services/armazenamento.py`), o 2PC completo (`participante.py`/`coordenador.py`), as rotas internas protegidas, o Dockerfile e o `docker-compose.yml`, o script de observabilidade (`agencia/transacoes.py`) e as duas Lambdas + `localstack/init.sh` da Parte F. As Partes A-C foram validadas de ponta a ponta nesta sessão rodando as 3 agências como processos Python reais (ver a nota de transparência no topo da seção "Sprint 4" do `RESPOSTAS.md`).

O que faltava era o que só podia ser feito numa máquina com Docker Desktop e uma conta LocalStack — nenhuma das duas coisas estava disponível no ambiente da sessão original em que este guia foi escrito.

---

## 0. Instalar o Docker Desktop

1. Baixe em **https://www.docker.com/products/docker-desktop/** e instale (pede reiniciar o Windows na primeira instalação).
2. Abra o Docker Desktop e espere o ícone da barra de tarefas mostrar "Docker Desktop is running".
3. Confirme num terminal:

```powershell
docker --version
docker compose version
```

---

## 1. Configurar os segredos

```powershell
cd "C:\dev\ICEIBank"
Copy-Item .env.example .env
```

Abra `.env` e troque pelo menos `ICEI_INTERNAL_SECRET` por um valor seu (qualquer string - as 3 agências usam o mesmo). Deixe `FALHA_2PC_0`, `FALHA_2PC_1`, `FALHA_2PC_2` e as variáveis de nuvem vazias por enquanto - você só preenche na hora de cada teste específico (seções 3 e 4).

---

## 2. Subir as 3 agências e confirmar o básico (prints obrigatórios 1-3)

```powershell
docker compose up --build -d
docker compose ps
```

Capture **`evidencias/sprint4/compose-up.png`** com as 3 agências (`agencia-0`, `agencia-1`, `agencia-2`) e o `rabbitmq` com status `running`/`healthy`.

Crie uma conta em cada agência e confirme:

```powershell
Invoke-RestMethod -Uri "http://localhost:4000/contas" -Method Post -ContentType "application/json" -Body '{"id":0,"nome_aluno":"Ana","senha":"1234","saldo_inicial":1000}'
Invoke-RestMethod -Uri "http://localhost:4001/contas" -Method Post -ContentType "application/json" -Body '{"id":1,"nome_aluno":"Bia","senha":"1234","saldo_inicial":500}'
```

Teste a persistência (reinicie a agência e confirme que a conta continua lá):

```powershell
docker compose restart agencia-0
$token = (Invoke-RestMethod -Uri "http://localhost:4000/auth/login" -Method Post -ContentType "application/json" -Body '{"id_conta":0,"senha":"1234"}').access_token
Invoke-RestMethod -Uri "http://localhost:4000/contas/0" -Method Get -Headers @{ Authorization = "Bearer $token" }
```

Capture **`evidencias/sprint4/persistencia-volume.png`** mostrando o saldo intacto depois do restart.

Confirme a proteção das rotas internas (a primeira chamada deve dar 401; a segunda, 200):

```powershell
Invoke-RestMethod -Uri "http://localhost:4000/2pc/transacoes" -Method Get
Invoke-RestMethod -Uri "http://localhost:4000/2pc/transacoes" -Method Get -Headers @{ "X-Internal-Secret" = "<o valor que voce colocou em ICEI_INTERNAL_SECRET>" }
```

Capture **`evidencias/sprint4/token-interno-401.png`**.

---

## 3. 2PC: commit, abort e os cenários de falha (prints 4-8)

Login na conta 0 (`$token` acima) e transfira entre agências:

```powershell
Invoke-RestMethod -Uri "http://localhost:4000/transferencias" -Method Post -ContentType "application/json" -Headers @{ Authorization = "Bearer $token" } -Body '{"id_origem":0,"id_destino":1,"valor":100}'
docker compose logs --tail=30 agencia-0 agencia-1 agencia-2
```

Capture **`2pc-commit.png`** com a resposta `status: "CONCLUIDA"` e os logs mostrando `2PC_VOTO_SIM`/`2PC_DECISAO_COMMIT`/`2PC_COMMIT_APLICADO`.

Repita com um valor maior que o saldo disponível (deve abortar, `422`, sem nenhum resíduo) e capture **`2pc-abort.png`**.

### Cenário de falha - participante (print 5)

```powershell
docker compose down
$env:FALHA_2PC_0 = "participante-apos-votar"
docker compose up -d
```

Transfira de novo da conta 0 para a conta 1. A agência 0 vai cair depois de votar SIM; como o `docker compose.yml` tem `restart: on-failure`, o Docker a reinicia sozinho em segundos. Espere um pouco e rode `agencia/transacoes.py` (seção 5 abaixo) ou veja os logs - a agência 0, ao voltar, deve registrar `2PC_RESOLVIDA_POR_CONSULTA`. Capture **`falha-participante.png`**. Depois:

```powershell
Remove-Item Env:FALHA_2PC_0
docker compose exec agencia-0 rm -f /dados/falha-*.consumida   # para poder repetir o cenario depois
docker compose down; docker compose up -d
```

### Cenário de falha - coordenador (print 6)

Descubra quem é a líder (normalmente a agência 2, a de maior ID):

```powershell
Invoke-RestMethod -Uri "http://localhost:4002/bully/lider"
```

```powershell
docker compose down
$env:FALHA_2PC_2 = "coordenador-antes-de-decidir"
docker compose up -d
```

Transfira de novo. A líder cai antes de decidir; os participantes ficam em dúvida com o dinheiro reservado (confirme com `GET /contas/{id}` - `reservado > 0`) até ela reiniciar e presumir ABORT. Capture **`falha-coordenador.png`**. Limpe a variável e o marcador como no cenário anterior.

### O bloqueio do 2PC (print 7, obrigatório - não pule)

Repita o cenário do coordenador, mas desta vez **pare** a agência assim que ela cair, antes que o Docker a reinicie sozinho:

```powershell
$env:FALHA_2PC_2 = "coordenador-antes-de-decidir"
docker compose up -d
docker compose stop agencia-2   # assim que ela cair
```

Espere ~10s e confirme que o dinheiro continua preso (`reservado > 0`, e um saque desse valor é recusado com `422`) e que os logs de `agencia-0`/`agencia-1` mostram `2PC_BLOQUEADA_AGUARDANDO_COORDENADOR`. Capture **`bloqueio.png`**. Depois:

```powershell
docker compose start agencia-2
```

e confirme que o bloqueio termina sozinho.

---

## 4. Script de observabilidade (print 9)

```powershell
docker compose exec agencia-0 python transacoes.py
```

Capture **`transacoes-js.png`** (o nome do print ficou como no roteiro original, mas o arquivo real é `transacoes.py`).

---

## 5. Nuvem local com LocalStack (prints 10-13)

### Conta e token

1. Crie uma conta em **https://www.localstack.cloud/** (plano gratuito "Hobby").
2. Copie o *auth token* no painel da conta e cole em `LOCALSTACK_AUTH_TOKEN` no `.env`.

### Empacotar as duas Lambdas

```powershell
cd "C:\dev\ICEIBank"
New-Item -ItemType Directory -Force -Path serverless\build | Out-Null
Compress-Archive -Path serverless\gerar_comprovante\handler.py -DestinationPath serverless\build\gerar-comprovante.zip -Force
Compress-Archive -Path serverless\consultar_comprovante\handler.py -DestinationPath serverless\build\consultar-comprovante.zip -Force
```

### Subir com o LocalStack e criar os recursos

```powershell
docker compose --profile nuvem up --build -d
Invoke-RestMethod -Uri "http://localhost:4566/_localstack/health"
```

Capture **`localstack-saude.png`**.

```powershell
docker compose exec localstack sh /scripts/init.sh
```

(Se der erro de permissão/rede no `docker.sock`, confirme que o Docker Desktop está com o compartilhamento de arquivos habilitado para a unidade onde está o projeto.)

### Testar o fluxo completo

Faça uma transferência de verdade (seção 3) e depois:

```powershell
docker compose exec localstack awslocal s3 ls s3://iceibank-comprovantes/comprovantes/
docker compose exec localstack awslocal dynamodb scan --table-name comprovantes
```

Capture **`comprovante-s3-dynamo.png`**. A primeira execução da Lambda pode demorar alguns segundos (o LocalStack prepara o ambiente de execução).

Consulte o comprovante pela API (troque `<API_ID>` pelo valor que `init.sh` imprimiu no final, e `<tx_id>` pelo da transferência):

```powershell
Invoke-RestMethod -Uri "http://localhost:4566/restapis/<API_ID>/dev/_user_request_/comprovantes/<tx_id>"
```

Capture **`api-comprovante.png`**.

Faça também uma transferência abortada (saldo insuficiente) e confirme que o comprovante dela existe, com `resultado: "ABORT"`.

### A nuvem fora do caminho crítico (print 13)

```powershell
docker compose stop localstack
```

Faça outra transferência - deve concluir normalmente. Nos logs da coordenadora (`docker compose logs agencia-2`, se ela for a líder) deve aparecer `NUVEM_PUBLICACAO_FALHOU`. Capture **`nuvem-fora-do-ar.png`**. Suba o LocalStack de novo (`docker compose --profile nuvem up -d`) e confirme que o comprovante dessa transferência específica **não** aparece (ela foi decidida com a nuvem fora do ar - ver Pergunta 3 da Parte F no `RESPOSTAS.md`, sobre o padrão outbox).

---

## 6. Depois de tudo

```powershell
git add evidencias/sprint4 RESPOSTAS.md
git commit -m "docs(sprint4): evidencias reais via docker e localstack"
```

Se algum cenário não se comportar como descrito aqui ou no `RESPOSTAS.md`, documente o que você observou em vez de forçar o resultado esperado - o próprio roteiro pede isso (seção 8.6: "se algum cenário não se comportar como o esperado, investigue... documente, não esconda").
