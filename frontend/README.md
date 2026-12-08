# NeuroTrack — frontend + backend

Dashboard do NeuroTrack (Next.js App Router) com API própria (Route Handlers)
e PostgreSQL via Prisma. Autenticação simples por sessão (cookie + JWT).

## Stack

- Next.js 16 / React 19 / Tailwind v4
- Prisma ORM 7 + `@prisma/adapter-pg` (sem binário nativo de engine — só o
  driver `pg`, o que simplifica bastante o Docker)
- PostgreSQL
- Auth: cookie httpOnly com JWT (`jose`) + senha com `bcryptjs`
- Empacotamento desktop opcional via Electron (`main.js` + `electron-builder`)
  — ver [Desktop (Electron)](#desktop-electron) abaixo

## Modelo de dados

4 tabelas (`prisma/schema.prisma`), todas com `id` `cuid()`:

- **Doctor** (`doctors`) — médica/login. `email` único, `passwordHash`
  (bcrypt). Uma médica tem várias sessões.
- **Patient** (`patients`) — paciente (bebê). `code` único (ex.:
  `NT-2024-0931`), nome, data de nascimento, gênero, nome/contato do
  responsável.
- **Session** (`sessions`) — uma sessão de gravação/teste, ligada a um
  paciente (`onDelete: Cascade`) e opcionalmente a uma médica (`onDelete:
  SetNull`). `status` (`EM_ANDAMENTO` → `CONCLUIDA`, depois `EM_ANALISE`/
  `SINALIZADA` manual) é só o estado do fluxo, não um veredito clínico — ver
  a seção abaixo. Guarda as métricas brutas (`trackingAccuracy`,
  `avgLatencyMs`, `saccadeCount`, `fixationDurationMs`), todas opcionais.
  `trackingAccuracy` já é preenchida pelo pipeline (porcentagem dos pontos em
  que olho e objeto estão do mesmo lado — ver
  `mapping.gaze_mapper.compute_tracking_percentage`); as outras três ainda
  não (ver `vision/pipeline/run_session.py`).
- **TrackingPoint** (`tracking_points`) — uma amostra `(timeSeconds,
  objectPosition, eyePosition)` por instante da sessão; é o que alimenta o
  gráfico "Posição do Objeto vs Posição do Olhar" na tela de resultados.
  Escrita de uma vez só, quando a sessão termina (`POST .../finish`).

Índices em `Session.patientId` e `TrackingPoint.sessionId` (toda consulta de
sessão/resultado filtra por um dos dois).

## Importante: métricas clínicas ainda não têm limiares definidos

O schema guarda as métricas brutas de uma sessão (`trackingAccuracy`,
`avgLatencyMs`, `saccadeCount`, `fixationDurationMs`) mas **nada no código
decide o que é "saudável" ou "sinalizado" a partir desses números** — isso
ainda não foi definido. O campo `status` da sessão é só o estado do fluxo de
gravação (`EM_ANDAMENTO` → `CONCLUIDA`), e pode ser marcado manualmente como
`EM_ANALISE` / `SINALIZADA` pelo médico na tela de resultados. Quando os
limiares forem definidos, é só plugar a regra onde esse campo é setado.

## Setup local

1. Instale as dependências:

   ```bash
   npm install
   ```

2. Banco de dados — duas opções:

   - **Sem Docker** (mais rápido para desenvolver): o Prisma roda um
     Postgres local sozinho.

     ```bash
     npx prisma dev
     ```

     Copie a connection string que ele imprime para `DATABASE_URL` no seu
     `.env` (veja `.env.example`).

   - **Com Docker**:

     ```bash
     docker compose up -d db
     ```

     Com `DATABASE_URL="postgresql://neuroeye:neuroeye@localhost:5433/neuroeye?schema=public"`.

3. Copie `.env.example` para `.env` e preencha `DATABASE_URL` e `AUTH_SECRET`.
   `NEXT_PUBLIC_EYE_CAMERA_URL`/`NEXT_PUBLIC_SCENE_CAMERA_URL` já vêm com um
   valor padrão (os nomes mDNS das placas — ver `Firmware/README.md`); só
   precisa mudar se as suas placas tiverem outro nome.

4. Rode as migrations e o seed (cria uma conta de médica + pacientes de
   exemplo):

   ```bash
   npm run db:migrate
   npm run db:seed
   ```

   Login de desenvolvimento: `sarah.jenkins@neurotrack.app` / `neurotrack-dev`.

5. Suba o servidor:

   ```bash
   npm run dev
   ```

## Como usar (passo a passo com prints)

Login de desenvolvimento (criado pelo `npm run db:seed`):
`sarah.jenkins@neurotrack.app` / `neurotrack-dev`.

![Tela de login do NeuroTrack](../docs/imagens/login.jpg)

### 1. Ver/cadastrar pacientes ("bebês")

A tela **Pacientes** lista todo mundo já cadastrado, com código, idade,
gênero e quantas sessões cada um já tem:

![Lista de pacientes cadastrados](../docs/imagens/lista_pacientes.jpg)

Clique em **Registrar paciente** (canto superior direito) pra abrir o
formulário de cadastro — nome, data de nascimento, gênero e contato do
responsável. O código (`NT-AAAA-NNNN`) é gerado sozinho ao salvar:

![Formulário de registro de novo paciente](../docs/imagens/novo_paciente.jpg)

### 2. Abrir o perfil e iniciar uma nova sessão

Clicando em **Ver perfil** na lista de pacientes você cai no histórico de
sessões daquele paciente — sessões concluídas mostram a precisão de
rastreamento direto na tabela, e sessões que ficaram "Em andamento" (gravação
começada e nunca terminada — normalmente por falha de câmera, ver
[limitações no README principal](../README.md#limitações-conhecidas-e-diagnóstico-de-problemas))
podem ser retomadas em **Continuar**:

![Perfil do paciente com o histórico de sessões](../docs/imagens/perfil_paciente_sessoes.jpg)

O botão **Nova Sessão** leva pra tela de gravação (`LiveSessionPanel.tsx`),
com o preview das duas câmeras, o campo pra subir a foto do objeto de
referência (obrigatório antes de **Iniciar Gravação**) e o cronômetro. Se as
placas estiverem desligadas, fora da rede, ou travadas (ver limitações acima),
é isso que aparece — "Sem sinal" nas duas câmeras:

![Tela de nova sessão sem sinal de câmera](../docs/imagens/nova_sessao_sem_sinal.jpg)

Com as câmeras respondendo, **Iniciar Gravação** sobe o pipeline Python de
verdade (ver [Gravação ao vivo](#gravação-ao-vivo-integração-com-o-vision)
abaixo); **Parar Gravação** encerra a captura e dispara o processamento
(iCatcher+ + rastreamento do objeto) automaticamente.

### 3. Ver o resultado de uma sessão concluída

Pela tabela de sessões do paciente, **Ver Resultados** abre o gráfico "Posição
do Objeto vs Posição do Olhar", a precisão de rastreamento e as demais
métricas da sessão, além do botão **Baixar relatório (PDF)**:

![Tela de resultados de uma sessão, com o gráfico olho vs objeto](../docs/imagens/resultados_sessao.jpg)

A tela **Resultados** (menu lateral) dá a visão geral de todas as sessões —
útil pra achar rápido a última sessão de cada paciente e quais foram
sinalizadas:

![Tela de visão geral de resultados](../docs/imagens/resultados_geral.jpg)

## Deploy (Docker)

```bash
AUTH_SECRET=$(openssl rand -base64 32) docker compose up -d --build
```

O `docker-compose.yml` sobe o Postgres, roda `prisma migrate deploy` uma vez
(serviço `migrate`) e só então inicia o app (`app`, build `standalone` do
Next.js). Rode o seed manualmente se quiser dados de exemplo em produção:

```bash
docker compose run --rm migrate npx prisma db seed
```

## Estrutura da API

Todas as rotas em `app/api/**` exigem sessão autenticada (ver `proxy.ts`),
exceto `/api/auth/*`.

- `POST /api/auth/login`, `POST /api/auth/logout`, `GET /api/auth/me`
- `POST /api/auth/register` — aberta só para criar a primeira conta; depois
  disso exige estar logado
- `GET/POST /api/patients`, `GET/PATCH/DELETE /api/patients/[id]`
- `GET/POST /api/patients/[id]/sessions` — `POST` inicia uma sessão
  (`EM_ANDAMENTO`)
- `GET /api/sessions`, `GET/DELETE /api/sessions/[id]`
- `GET /api/sessions/[id]/report` — gera o relatório em PDF da sessão
  (`lib/sessionReport.ts`, via `pdfkit`): dados do paciente, da sessão, as
  métricas brutas e o gráfico objeto-vs-olho desenhado à mão (sem depender de
  navegador headless). Botão "Baixar relatório (PDF)" na tela de resultados.
- `POST /api/sessions/[id]/finish` — encerra a sessão e grava
  duração/métricas/série de rastreamento; é o `vision/pipeline` quem chama
  essa rota ao final do processamento (ver seção abaixo), não o navegador
- `PATCH /api/sessions/[id]/status` — ajuste manual de status pelo médico
- `POST /api/sessions/[id]/record/start` — recebe a foto do objeto
  (`multipart/form-data`) e sobe o pipeline Python em modo ao vivo
- `POST /api/sessions/[id]/record/stop` — sinaliza esse processo pra parar
  de gravar e processar sozinho

## Gravação ao vivo (integração com o `vision/`)

A tela "Nova sessão" (`components/LiveSessionPanel.tsx`) não só mostra os
streams MJPEG das câmeras (`<img src={NEXT_PUBLIC_EYE_CAMERA_URL}>` — um
`<img>` reproduz `multipart/x-mixed-replace` nativamente, sem precisar de
`<video>`), ela também controla a gravação de verdade:

1. **Iniciar Gravação** → `POST /api/sessions/[id]/record/start`
   ([route.ts](app/api/sessions/[id]/record/start/route.ts)): salva a foto do
   objeto em `vision/data/templates/<id>.jpg` e sobe
   `python -m pipeline.run_session live-record` como subprocesso (via
   `.venv/Scripts/python.exe` dentro de `vision/`), registrado num mapa em
   memória (`lib/liveRecording.ts`) — assume que este servidor Next.js roda
   como um único processo local, o que vale pra este projeto (ver
   `vision/README.md` pro que esse comando faz).
2. **Parar Gravação** → `POST /api/sessions/[id]/record/stop`
   ([route.ts](app/api/sessions/[id]/record/stop/route.ts)): só cria o
   arquivo `vision/data/sessions/<id>/.stop`, que o processo Python já está
   checando. A partir daí quem continua é o próprio Python: ele para de
   gravar, roda o iCatcher+ e o rastreamento do objeto, e manda o resultado
   pro dashboard sozinho via `POST /api/sessions/[id]/finish`.
3. O painel fica consultando `GET /api/sessions/[id]` a cada poucos segundos
   até o `status` sair de `EM_ANDAMENTO` (vira `CONCLUIDA`) — com um timeout
   de alguns minutos, caso o processamento trave ou falhe. Qualquer erro do
   lado Python fica em `vision/data/sessions/<id>/pipeline.log`.

Pré-requisito: o ambiente virtual do `vision/` (`vision/.venv`) já criado e
com as dependências instaladas (ver `vision/README.md`), e `vision/.env` com
`NEUROEYE_EMAIL`/`NEUROEYE_PASSWORD` de uma médica válida — é essa conta que
o pipeline usa pra logar e mandar o resultado. Sem hardware de verdade (placas
desligadas ou fora da rede), a gravação simplesmente não captura frame
nenhum e o processamento depois falha por falta de vídeo — o painel mostra
isso através do timeout acima, e o motivo fica no `pipeline.log`.

## Desktop (Electron)

`main.js` empacota o dashboard como app desktop (Windows, instalador NSIS)
via `electron-builder`, pensado pra rodar numa máquina só, sem precisar
abrir o navegador manualmente:

```bash
npm run electron:dev     # roda o Next em dev + abre uma janela Electron apontando pra ele
npm run electron:build   # build de produção (Next standalone) + empacota o instalador .exe
```

Em produção (`app.isPackaged`), o Electron sobe o build `standalone` do
Next como subprocesso filho, com `AUTH_SECRET` gerado e persistido por
instalação (`userData/auth-secret.txt`) em vez de fixo no código, e espera a
porta 3000 responder antes de abrir a janela. `DATABASE_URL` aponta pro
Postgres local (`docker-compose.yml`, porta 5433).

## Comandos úteis do Prisma

```bash
npm run db:studio    # UI para inspecionar o banco
npm run db:migrate   # nova migration em dev
npm run db:deploy    # aplica migrations pendentes (produção)
```
