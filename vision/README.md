# vision

Processamento offline das sessões: pega os vídeos gravados pelas duas câmeras,
estima pra onde o paciente está olhando e decide se bate com a posição do
objeto. Roda à parte do dashboard (Next.js) — os dois só se falam por HTTP,
no fim do pipeline (e, no modo ao vivo, também no início/fim da gravação).

```
capture/    grava os streams MJPEG das câmeras em vídeo, durante a sessão
gaze/       estima pra onde o olho está olhando, frame a frame
mapping/    calibração + posição do objeto na cena -> "olhando pro objeto?"
pipeline/   orquestra as etapas acima e envia o resultado pro dashboard
scripts/    testes manuais pontuais com vídeo/câmera real (não entram no pytest)
data/       vídeos, templates e arquivos intermediários (gitignored)
```

## Módulos

- **`capture/camera_source.py`** — `MjpegRecorder`: lê um stream MJPEG puro
  (`multipart/x-mixed-replace`, o mesmo que as placas ESP32-S3 e o `<img>` do
  dashboard consomem) e grava cada frame em vídeo, junto com um
  `.timestamps.csv` com o horário real de chegada de cada frame.
- **`capture/session_recorder.py`** — `SessionRecorder`: roda dois
  `MjpegRecorder` (olho + cena) em paralelo, threads separadas, com a mesma
  origem de relógio (`start_time`) pra manter os dois `.timestamps.csv`
  comparáveis mesmo com jitter de Wi-Fi diferente em cada placa. Também define
  `paths_for(session_id)`, que decide onde cada sessão grava seus arquivos
  (`data/sessions/<id>/{eye,scene}.mp4`).
- **`gaze/icatcher_adapter.py`** — roda o [iCatcher+](https://github.com/yoterel/iCatcher) (modelo publicado,
  treinado especificamente pra olhar de bebês) sobre o vídeo do olho e
  devolve um rótulo categórico por frame: `left`/`right`/`away`/`noface`/
  `nobabyface`/`none`. É a via **estável** de estimar o olhar (ao contrário da
  via experimental abaixo).
- **`mapping/calibration.py`** — `Calibration`/`load_calibration(profile)`:
  mapeia cada rótulo do iCatcher+ pra uma posição horizontal -1..1
  (`DEFAULT_LABEL_POSITIONS = {"left": -1.0, "right": 1.0}`). `away` e os
  rótulos de "sem detecção" ficam de propósito sem mapeamento — melhor pular
  o frame (`gaze_mapper` descarta) do que inventar uma posição. Dá pra
  carregar um perfil diferente de `mapping/profiles/<nome>.json`.
- **`mapping/target_zone.py`** — `track_object`/`PlateTracker`: acha o objeto
  de referência na câmera de cena pela **cor** — lê a matiz (hue HSV)
  dominante de uma foto de referência do objeto e, em cada frame, segmenta a
  região da mesma cor (`cv2.inRange` + filtros morfológicos) e usa o maior
  contorno encontrado. Essa é a segunda versão do tracker: a primeira
  (template matching multi-escala com CLAHE + `TM_CCOEFF_NORMED`, porta do
  `plate_tracker.py` do repositório `joaovpavan/child-eye-tracking`, MIT)
  travava em paredes e chão lisos porque o CLAHE realça até o "textura" de
  superfícies planas o suficiente pra competir com um brinquedo de cor sólida
  — ver a [seção de limitações](../README.md#limitações-conhecidas-e-diagnóstico-de-problemas)
  no README principal. Re-detecta a cada frame em vez de rastrear entre
  detecções (um tracker CSRT/MIL testado "derivava" pra outro objeto da mesma
  cor e nunca se autocorrigia). `build_object_position_fn` transforma a lista
  esparsa de amostras num lookup por tempo (snap pro vizinho mais próximo).
- **`mapping/gaze_mapper.py`** — `map_to_tracking_points`: junta rótulo do
  iCatcher+ (já convertido pela calibração) + posição do objeto no mesmo
  instante → lista de `TrackingPoint(time_seconds, object_position,
  eye_position)`, o mesmo formato que o dashboard guarda e desenha no
  gráfico. `compute_tracking_percentage`: a partir dessa lista, calcula a
  porcentagem de pontos em que olho e objeto estão do mesmo lado (ambos
  `< 0` ou ambos `> 0`) — como o iCatcher+ só dá `left`/`right` (nunca uma
  posição contínua), "mesmo lado" é o critério mais fino que dá pra usar; não
  é a mesma coisa que "o olhar caiu exatamente sobre o objeto". `None` quando
  não há pontos. É o valor enviado como `trackingAccuracy` pro dashboard.
- **`pipeline/run_session.py`** — orquestra tudo. Ver "Fluxo de uma sessão"
  abaixo.
- **`pipeline/api_client.py`** — `DashboardClient`: único ponto de contato
  com o dashboard. Loga como médica (`NEUROEYE_EMAIL`/`NEUROEYE_PASSWORD`) e
  chama `POST /api/sessions/{id}/finish` — nunca toca o Postgres direto, pra
  o dashboard continuar sendo o dono único dos dados.
- **`pipeline/results.py`** — salva os `TrackingPoint` localmente em CSV,
  texto-resumo e (opcional) gráfico PNG, pra testar sem precisar do
  dashboard rodando.

## Fluxo de uma sessão

### Modo manual (gravação com duração fixa)

1. Durante a gravação, `capture.SessionRecorder` salva `eye.mp4` e `scene.mp4`
   em `data/sessions/<session_id>/`, cada um com um `.timestamps.csv` do
   lado — o horário real de chegada de cada frame no PC, numa origem de
   relógio compartilhada entre as duas câmeras. Isso existe porque as duas
   placas ESP32 são independentes e o Wi-Fi varia a latência de cada uma
   de um jeito diferente: gravar assumindo um fps fixo deixaria os dois
   vídeos saírem de sincronia ao longo da sessão. `gaze.icatcher_adapter`
   e `mapping.target_zone` usam esse horário real em vez do fps quando o
   arquivo existe.
2. Depois que a sessão termina, `pipeline/run_session.py process <session_id>` roda:
   - `gaze.icatcher_adapter` no `eye.mp4` → lista de (tempo, rótulo de olhar).
   - `mapping.target_zone` no `scene.mp4` → posição do objeto por frame,
     a partir de uma foto de referência do objeto em `data/templates/`.
   - `mapping.calibration` converte cada rótulo (`left`/`right`) numa posição
     -1..1; `mapping.gaze_mapper` junta essa posição com a do objeto no
     mesmo instante → série de `TrackingPoint`.
   - `pipeline.api_client` loga como médica e envia essa série pro dashboard
     via `POST /api/sessions/{id}/finish` (mesma rota que o frontend já usa).

### Modo ao vivo (usado pelos botões Iniciar/Parar Gravação do dashboard)

O dashboard não sabe de antemão quanto tempo a gravação vai durar, então em
vez do `record` (duração fixa) ele usa o subcomando `live-record`:

```bash
python -m pipeline.run_session live-record <session_id> \
  --eye-url http://eye-cam-XXXX.local/stream \
  --scene-url http://eye-cam-YYYY.local/stream \
  --template data/templates/<session_id>.jpg \
  --stop-flag data/sessions/<session_id>/.stop
```

`record_until_stopped` grava e fica checando se `--stop-flag` apareceu (um
arquivo vazio) em vez de dormir por uma duração fixa; assim que aparece, para
a gravação e **já roda `process` sozinho em seguida** — uma única chamada de
processo cobre gravar → processar → mandar pro dashboard. Quem cria e apaga
esse arquivo é o backend do dashboard (`frontend/app/api/sessions/[id]/record/
{start,stop}`), que também é quem sobe esse processo Python como subprocesso
— ver [`frontend/README.md`](../frontend/README.md#gravação-ao-vivo-integração-com-o-vision).

Nada aqui decide se o resultado é "saudável" ou "sinalizado" — isso continua
em aberto, como já decidido pro resto do projeto. O pipeline só mede e manda
os dados brutos.

## Setup local

```bash
python -m venv .venv
.venv/Scripts/activate   # ou source .venv/bin/activate no Linux/Mac
pip install -r requirements-dev.txt   # inclui requirements.txt + pytest
```

O iCatcher+ também precisa do `ffmpeg` instalado e visível no PATH.

Copie `.env.example` pra `.env` e preencha:

```
NEUROEYE_API_URL=http://localhost:3000       # URL do dashboard (frontend/)
NEUROEYE_EMAIL=sarah.jenkins@neurotrack.app   # login de médica usado pelo pipeline
NEUROEYE_PASSWORD=neurotrack-dev
```

Pra testar com vídeo real ou ao vivo com o ESP32, veja [`TESTING.md`](TESTING.md).

## Testes

```bash
pytest
```

Cobre `mapping.calibration`, o parser do iCatcher+, o rastreamento do
objeto (com vídeo sintético, sem precisar de câmera de verdade), o
`gaze_mapper`, o cliente de API (mockado, não chama o dashboard de verdade),
a orquestração do `run_session` (incluindo `record_until_stopped`) e, na
branch `gaze-projection`, o pipeline experimental de projeção do olhar
descrito mais abaixo.

## Rodando

```bash
# 1. grava a sessão com duração fixa (roda durante a gravação em si)
python -m pipeline.run_session record <session_id> --eye-url http://<ip-camera-olho>/stream --scene-url http://<ip-camera-cena>/stream --duration 60

# 1b. ou grava até aparecer um sinal de parada + processa sozinho ao final
#     (é o que o dashboard chama nos botões Iniciar/Parar Gravação — ver acima)
python -m pipeline.run_session live-record <session_id> --eye-url http://<ip-camera-olho>/stream --scene-url http://<ip-camera-cena>/stream --template data/templates/<objeto>.jpg --stop-flag data/sessions/<session_id>/.stop

# 2a. processa o vídeo já gravado e manda o resultado pro dashboard
python -m pipeline.run_session process <session_id> --template data/templates/<objeto>.jpg

# 2b. ou só calcula e salva localmente (CSV + resumo + gráfico), sem precisar do dashboard
python -m pipeline.run_session results <session_id> --template data/templates/<objeto>.jpg --plot
```

O template é só uma foto de referência do objeto usado na sessão (recortada,
sem fundo demais). No fluxo manual, salva uma vez em `data/templates/`; no
fluxo ao vivo pelo dashboard, é o próprio médico quem faz o upload na tela da
sessão e o backend salva em `data/templates/<session_id>.jpg`.

Scripts de teste manual pontual (não entram no `pytest`, pensados pra rodar
um vídeo/câmera real na mão e olhar o resultado):

- `scripts/check_camera.py <url>` — só confere se um stream MJPEG de uma
  placa está respondendo.
- `scripts/try_icatcher.py` / `scripts/try_target_zone.py` — rodam só uma
  etapa do pipeline (iCatcher+ ou rastreamento do objeto) isoladamente.

Tudo roda na máquina local — nada sobe pra nuvem ainda.

## Experimental: projeção do olhar (branch `gaze-projection`)

iCatcher+ só classifica o olhar em `left`/`right`/`away` (3 categorias) — dá
pra saber a direção geral, mas não se o olhar está caindo exatamente sobre o
objeto. Como as duas câmeras ficam fixas juntas nos óculos presos no bebê (a
relação entre elas não muda com o movimento da cabeça), é possível estimar
uma posição contínua do olhar e calibrá-la contra a própria posição
rastreada do objeto, sem precisar de pose de cabeça nem de geometria 3D:

```
gaze/iris_features.py           landmarks da íris -> deslocamento -1..1 (função pura)
gaze/iris_tracker.py            roda um detector (mediapipe FaceLandmarker) sobre o vídeo do olho
mapping/gaze_calibration.py     ajusta uma reta: deslocamento da íris -> posição do objeto
mapping/calibration_quality.py  checa se essa calibração é internamente consistente (sem vídeo)
pipeline/gaze_projection.py     junta tudo e gera os mesmos TrackingPoint de sempre
scripts/try_gaze_projection.py  teste manual com vídeos reais (olho + cena + template)
scripts/visualize_iris.py       gera um vídeo com overlay do deslocamento da íris, pra debug visual
```

A calibração usa o próprio objeto rastreado como gabarito: assume que, na
gravação usada pra calibrar, o bebê está de fato acompanhando o objeto. Não
tem como confirmar isso automaticamente — nenhum método publicado resolve
esse problema pra essa população (ver `reports/Projeção do olhar infantil
sem calibração.md`). O que dá pra fazer, e é o que `calibration_quality.py`
faz, é checar se a calibração é *consistente com ela mesma*: ajusta em
metade do trecho e testa na outra metade (holdout), e compara se o erro
deriva da primeira pra segunda metade (pode indicar que a criança parou de
seguir o objeto no meio do trecho) - a mesma ideia usada em Capparini et al.
2023 pra correção offline de calibração em bebês. Isso não prova atenção,
só sinaliza quando os dados não se sustentam sozinhos.

Isso tudo é uma aproximação experimental, isolada nessa branch — o pipeline
estável em `run_session.py`/`gaze_mapper.py` não muda e não depende de nada
disso. `pipeline/gaze_projection.py` ainda não está ligado ao
`DashboardClient` (não manda resultado pro dashboard sozinho) — pra isso,
hoje, é precisa chamar `build_projected_tracking_points` e enviar o
resultado manualmente, ou trocar `run_session.build_tracking_points` por ele
num teste local.

Teste manual:

```bash
python scripts/try_gaze_projection.py data/sessions/<id>/eye.mp4 data/sessions/<id>/scene.mp4 --template data/templates/<objeto>.jpg --output data/sessions/<id>/projected --plot
```

Na primeira vez, baixa um modelo pequeno (~4MB) do mediapipe em
`data/models/face_landmarker.task` — bem menor que o do iCatcher+, mas ainda
precisa de internet na primeira execução.
