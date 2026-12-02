# vision

Processamento offline das sessões: pega os vídeos gravados pelas duas câmeras,
estima pra onde o paciente está olhando e decide se bate com a posição do
objeto. Roda à parte do dashboard (Next.js) — os dois só se falam por HTTP,
no fim do pipeline.

```
capture/    grava os streams MJPEG das câmeras em vídeo, durante a sessão
gaze/       roda o iCatcher+ sobre o vídeo do olho -> rótulo de olhar por frame
mapping/    rótulo de olhar + posição do objeto na cena -> "olhando pro objeto?"
pipeline/   orquestra as três etapas acima e envia o resultado pro dashboard
data/       vídeos, templates e arquivos intermediários (gitignored)
```

## Fluxo de uma sessão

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
     usando template matching multi-escala (porta do `plate_tracker.py` do
     repositório `joaovpavan/child-eye-tracking`, MIT) a partir de uma foto
     de referência do objeto em `data/templates/`.
   - `mapping.gaze_mapper` combina rótulo de olhar + posição do objeto →
     série de `(timeSeconds, objectPosition, eyePosition)`.
   - `pipeline.api_client` loga como médica e envia essa série pro dashboard
     via `POST /api/sessions/{id}/finish` (mesma rota que o frontend já usa).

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

Pra testar com vídeo real ou ao vivo com o ESP32, veja [`TESTING.md`](TESTING.md).

## Testes

```bash
pytest
```

Cobre `calibration`, o parser do iCatcher+, o rastreamento do objeto (com
vídeo sintético, sem precisar de câmera de verdade), o `gaze_mapper`, o
cliente de API (mockado, não chama o dashboard de verdade) e a orquestração
do `run_session`.

Configure o `.env` (copie de `.env.example`) com a URL do dashboard e um
login de médica pro pipeline conseguir mandar o resultado.

## Rodando

```bash
# 1. grava a sessão (roda durante a gravação em si)
python -m pipeline.run_session record <session_id> --eye-url http://<ip-camera-olho>/stream --scene-url http://<ip-camera-cena>/stream --duration 60

# 2a. processa o vídeo gravado e manda o resultado pro dashboard
python -m pipeline.run_session process <session_id> --template data/templates/<objeto>.jpg

# 2b. ou só calcula e salva localmente (CSV + resumo + gráfico), sem precisar do dashboard
python -m pipeline.run_session results <session_id> --template data/templates/<objeto>.jpg --plot
```

O template é só uma foto de referência do objeto usado na sessão (recortada,
sem fundo demais), salva uma vez em `data/templates/`.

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
disso.

Teste manual:

```bash
python scripts/try_gaze_projection.py data/sessions/<id>/eye.mp4 data/sessions/<id>/scene.mp4 --template data/templates/<objeto>.jpg --output data/sessions/<id>/projected --plot
```

Na primeira vez, baixa um modelo pequeno (~4MB) do mediapipe em
`data/models/face_landmarker.task` — bem menor que o do iCatcher+, mas ainda
precisa de internet na primeira execução.
