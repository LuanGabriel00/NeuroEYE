# NeuroEYE — FirmWare Configuration (ESP32-S3)

Firmware para **ESP32-S3** que captura vídeo de uma **webcam USB (UVC)** e o transmite pela rede Wi-Fi em **MJPEG sobre HTTP**. Foi pensado como módulo de captura para **rastreamento ocular** (detecção de pupila): uma placa fica voltada para o olho e, opcionalmente, outra para a cena, e o PC recebe os dois vídeos, sincroniza e processa.

> Autores: Gabrieli Jorge Barbosa, Luan Gabriel e Nycollas Moretz Sohn Goncalves Ramos da Silva · Licença: MIT License

---

## Sumário

- [Funcionalidades](#funcionalidades)
- [Como funciona](#como-funciona)
- [Hardware necessário](#hardware-necessário)
- [Requisitos de software](#requisitos-de-software)
- [Compilando e gravando](#compilando-e-gravando)
- [Primeiro uso: portal Easy Wi-Fi](#primeiro-uso-portal-easy-wi-fi)
- [Acessando o vídeo](#acessando-o-vídeo)
- [Duas câmeras em paralelo e sincronização](#duas-câmeras-em-paralelo-e-sincronização)
- [Parâmetros ajustáveis](#parâmetros-ajustáveis)
- [Limitações conhecidas](#limitações-conhecidas)
  - [Travamento de câmera ao vivo: diagnóstico e correção](#travamento-de-câmera-ao-vivo-diagnóstico-e-correção)
- [Solução de problemas](#solução-de-problemas)

---

## Funcionalidades

- Streaming **MJPEG** (`multipart/x-mixed-replace`) de uma webcam USB UVC conectada à porta USB-OTG do ESP32-S3.
- **Easy Wi-Fi Setup:** na primeira execução (ou quando a rede salva não está disponível), a placa abre uma rede própria com uma página para escolher o Wi-Fi e digitar a senha. As credenciais ficam salvas na NVS.
- **Endereço estável pelo nome:** a placa se anuncia por **mDNS** como `eye-cam-XXXX.local` (`XXXX` = últimos dois bytes do MAC). O IP vem do DHCP e pode mudar de roteador para roteador, mas o nome continua o mesmo.
- Reabertura automática da câmera se o cabo USB for desplugado e plugado de novo.
- Memória de vídeo em **PSRAM Octal** (8 MB), para buffers grandes sem faltar RAM para o Wi-Fi.
- Ferramentas para o PC que recebem **duas câmeras**, emparelham os frames pelo horário e exibem tudo numa página HTTP.

## Como funciona

```mermaid
flowchart LR
    W1[Webcam USB UVC] -- USB OTG --> E1[ESP32-S3 #1<br/>eye-cam-XXXX.local]
    W2[Webcam USB UVC] -- USB OTG --> E2[ESP32-S3 #2<br/>eye-cam-YYYY.local]
    E1 -- "HTTP :80 /stream (MJPEG)" --> PC
    E2 -- "HTTP :80 /stream (MJPEG)" --> PC
    PC["PC<br/>dashboard (preview) +<br/>vision/capture (grava + emparelha)"] --> B[Navegador<br/>http://localhost:3000]
```

Dentro do firmware:

1. O driver **UVC host** entrega cada frame JPEG por callback (tarefa fixada no Core 1).
2. O callback copia o frame mais recente para um buffer compartilhado, protegido por mutex.
3. O servidor HTTP (Core 0) copia esse frame para um buffer local de cada cliente e o envia pela rede, sem segurar o mutex durante o envio.
4. Rotas: `/` (página simples com o vídeo) e `/stream` (MJPEG puro).

## Hardware necessário

| Item | Detalhe |
|---|---|
| Placa | **ESP32-S3-N16R8** (16 MB de flash, 8 MB de PSRAM **Octal**) com USB-OTG |
| Câmera | Webcam **UVC** que entregue **MJPEG** (a maioria das webcams baratas entrega) |
| Cabo/adaptador | Adaptador USB-OTG para ligar a webcam na porta **USB/OTG** da placa |
| Alimentação da câmera | A porta OTG precisa fornecer **5 V (VBUS)** à webcam. Em muitas placas é preciso fechar o jumper/pad "USB-OTG" ou usar um hub USB alimentado |
| Rede | Wi-Fi **2,4 GHz** |

Observações sobre a placa:

- Placas com duas portas USB: use a porta **UART/COM** para gravar e ver o log, e a porta **USB/OTG** para a webcam.
- Os GPIOs **35, 36 e 37** ficam reservados pela PSRAM Octal. Os pinos USB do S3 são GPIO19 (D−) e GPIO20 (D+).

## Requisitos de software

- **ESP-IDF 6.x** (testado com 6.2).
- Componentes do registro da Espressif (instalados pelo `idf_component.yml`):

  ```yaml
  dependencies:
    espressif/usb_host_uvc: "^2.0.0"
    espressif/mdns: "*"
  ```

- No PC (para as ferramentas de recepção): Linux com `libcurl` e `libturbojpeg` (versão em C) ou Python 3 com OpenCV, Flask e requests (versão em Python).

## Compilando e gravando

```bash
cd NeuroEYE/Firmware
idf.py set-target esp32s3
idf.py build
idf.py -p /dev/ttyACM0 flash monitor      # ajuste a porta (ttyACM0 / ttyUSB0)
```

### Configuração do `sdkconfig`

O projeto depende destes ajustes. O jeito mais seguro é mantê-los em `sdkconfig.defaults` (apague o `sdkconfig` antigo antes de recompilar, porque os valores já existentes nele vencem os defaults):

```
# PSRAM Octal (N16R8) e flash de 16 MB
CONFIG_SPIRAM=y
CONFIG_SPIRAM_MODE_OCT=y
CONFIG_SPIRAM_SPEED_80M=y
CONFIG_ESPTOOLPY_FLASHMODE_QIO=y
CONFIG_ESPTOOLPY_FLASHFREQ_80M=y
CONFIG_ESPTOOLPY_FLASHSIZE_16MB=y

# Webcams UVC têm descriptors grandes
CONFIG_USB_HOST_CONTROL_TRANSFER_MAX_SIZE=1024

# Recomendados para o desempenho do vídeo
CONFIG_FREERTOS_HZ=1000
CONFIG_LWIP_TCP_SND_BUF_DEFAULT=32768
```

No log de boot você deve ver `esp_psram: Found 8MB PSRAM device`. Se aparecer `quad_psram: PSRAM chip is not connected`, o modo da PSRAM está errado (veja a [solução de problemas](#solução-de-problemas)).

## Primeiro uso: portal Easy Wi-Fi

1. Ligue a placa sem nenhuma rede salva. Ela abre a rede **`EyeCam-Setup-XXXX`** (aberta, sem senha).
2. Conecte o celular ou o PC nessa rede e abra **`http://192.168.4.1`**.
3. Escolha sua rede Wi-Fi (2,4 GHz), digite a senha e toque em **Salvar e Conectar**.
4. A página mostra o IP recebido e o nome mDNS. Em seguida a placa reinicia no modo câmera.

Se a rede salva não estiver disponível (por exemplo, a placa foi levada para outro lugar), depois de algumas tentativas o portal reabre sozinho. Para apagar a rede salva à força: `idf.py erase-flash` e grave o firmware de novo.

## Acessando o vídeo

No log de boot aparecem o IP e o nome:

```
I eye:stream: Conectado! Abra http://192.168.0.105/stream
I eye:stream: mDNS ready — http://eye-cam-a004.local/stream
```

| Endereço | O que é |
|---|---|
| `http://<ip>/` ou `http://eye-cam-XXXX.local/` | Página com o vídeo |
| `http://<ip>/stream` ou `http://eye-cam-XXXX.local/stream` | Stream MJPEG puro (para OpenCV, `curl`, o dashboard, `vision/capture`...) |

Exemplo em Python:

```python
import cv2
cap = cv2.VideoCapture("http://eye-cam-a004.local/stream")
ok, frame = cap.read()
```

**Resolvendo `.local` no Linux:** instale `sudo apt install avahi-daemon libnss-mdns` e confira que a linha `hosts:` de `/etc/nsswitch.conf` contém `mdns4_minimal [NOTFOUND=return]` antes de `dns`. Teste com `getent hosts eye-cam-XXXX.local`. Windows 10+, macOS e iOS resolvem `.local` nativamente; no Android depende da versão. Redes de convidados ou corporativas costumam bloquear mDNS: nesses casos use o IP.

## Duas câmeras em paralelo e sincronização

Cada placa roda o mesmo firmware e recebe um nome próprio (`eye-cam-XXXX`). As webcams capturam de forma independente e o Wi-Fi acrescenta atraso variável, então a sincronização é feita **por software, no PC**.

Isso já é feito de duas formas pelo resto do projeto, sem precisar de nenhuma
ferramenta separada aqui no `Firmware/`:

- **Ver os dois streams ao vivo, lado a lado:** a tela "Nova Sessão" do
  dashboard (`frontend/components/LiveSessionPanel.tsx`) já mostra as duas
  câmeras ao mesmo tempo (`<img src={NEXT_PUBLIC_EYE_CAMERA_URL}>` e
  `<img src={NEXT_PUBLIC_SCENE_CAMERA_URL}>` — ver
  [`frontend/README.md`](../frontend/README.md)).
- **Gravar e emparelhar os frames por horário real de chegada:**
  `vision/capture/session_recorder.py` (`SessionRecorder`) grava os dois
  streams em paralelo (uma thread por câmera) a partir da mesma origem de
  relógio, e salva um `.timestamps.csv` por vídeo com o horário real de
  chegada de cada frame — usado depois pelo pipeline de visão pra alinhar o
  rótulo do olhar com a posição do objeto no mesmo instante, mesmo que as
  duas câmeras tenham derivado de fps ao longo da sessão (ver
  [`vision/README.md`](../vision/README.md)).

> Um par de ferramentas antigas (`pair_server.c` em C e `sync.py` em Python)
> fazia algo parecido de forma manual, fora do dashboard — foram removidas do
> repositório por ficarem redundantes com o que o dashboard e o
> `vision/capture/` já cobrem hoje.

## Parâmetros ajustáveis

No `main/main.c`:

| Constante | Padrão | Observação |
|---|---|---|
| `UVC_WIDTH` × `UVC_HEIGHT` | 640 × 480 | A câmera precisa oferecer MJPEG nessa resolução |
| `UVC_FPS` | 15 | A câmera precisa oferecer esse fps em MJPEG |
| `UVC_MAX_FRAME_SIZE` | 256 KB | Se aparecer `Overflow de frame buffer`, aumente ou reduza a resolução |

Para listar o que a webcam suporta, ligue-a num PC Linux: `v4l2-ctl --list-formats-ext -d /dev/video0` e procure entradas `MJPG`.

**Sobre 60 fps:** o USB do ESP32-S3 é Full-Speed (12 Mbps) e o Wi-Fi sustenta algo entre 10 e 20 Mbps de TCP. Na prática 60 fps só cabe em resoluções baixas (como 320×240); em 640×480 o mais realista é 15 a 30 fps.

## Limitações conhecidas

- O servidor HTTP do ESP atende **uma requisição por vez**, e um stream não termina. Enquanto alguém assiste ao `/stream` de uma placa, qualquer outra conexão com **a mesma placa** (segunda aba, outro aparelho, o `vision/capture` gravando em paralelo) fica esperando. Use **um espectador por placa**. No dashboard (`frontend/`), isso significa que o preview ao vivo (`<img>` na tela de sessão) e a gravação de verdade pelo pipeline Python **disputam a mesma placa** — ver abaixo.
- Só Wi-Fi **2,4 GHz**.
- Sem HTTPS nem autenticação no stream, e o portal de configuração é uma rede **aberta**: use apenas em rede local de confiança.
- mDNS não funciona em redes que bloqueiam multicast ou isolam clientes (AP isolation).
- **Travamento permanente após erro de USB (`UVC_HOST_TRANSFER_ERROR`/`UVC_HOST_FRAME_BUFFER_OVERFLOW`)** — causou a falha de câmera na apresentação ao vivo do projeto. Ver diagnóstico completo e correção abaixo.

### Travamento de câmera ao vivo: diagnóstico e correção

**Sintoma observado:** durante o uso ao vivo (fora do laboratório, em rede Wi-Fi
com mais interferência/gente conectada), as duas câmeras param de responder
depois de um tempo — a página de sessão mostra "Sem sinal" e a gravação nunca
termina de processar. Desligar e religar a placa sempre resolvia
temporariamente, o que é o sintoma clássico de um **deadlock no firmware**, não
de uma falha momentânea de rede (essa última se recuperaria sozinha).

**Causa raiz (duas, que se somam):**

1. **O driver UVC host só _logava_ os erros de transferência USB, nunca
   avisava o resto do firmware.** `uvc_event_cb` (linha ~86) recebia
   `UVC_HOST_TRANSFER_ERROR` e `UVC_HOST_FRAME_BUFFER_OVERFLOW` — exatamente o
   tipo de erro esperado quando o barramento USB sofre um glitch — e só
   imprimia um aviso no log. A flag `s_cam_disconnected`, que é o único jeito
   de `uvc_manager_task` saber que precisa fechar e reabrir o stream UVC
   (linhas ~149-165), nunca era setada nesses dois casos. Resultado: a câmera
   ficava com o driver USB travado *pra sempre*, sem que nada no firmware
   tentasse se recuperar.
2. **`stream_handler` (o laço que serve `/stream` pra um cliente) não tinha
   nenhum timeout.** Enquanto nenhum frame novo chegasse, ele só ficava dando
   `vTaskDelay(5)` e tentando de novo, indefinidamente. Como o servidor HTTP
   do ESP32 atende **uma única tarefa** por vez (ver limitação acima), um
   cliente preso nesse laço — por causa do problema 1 — trava a única tarefa
   do servidor HTTP pra sempre. Nenhum cliente novo (nem o preview do
   navegador, nem o pipeline Python tentando reconectar) consegue ser
   atendido depois disso, mesmo que a câmera volte a funcionar.

Ou seja: um glitch USB pontual (mais provável com mais tempo ligado e mais
ruído elétrico/de rádio por perto, como numa sala cheia durante uma
apresentação) nunca mais se recuperava sozinho, e deixava a placa
inteiramente surda até alguém desligar e religar na mão.

**Correção já escrita** (em `main/main.c`, veja o diff — **ainda não
regravada nas placas nem mesclada na branch `main`**, é o próximo passo):

```c
// 1. Avisar o resto do firmware quando o UVC falhar de verdade
case UVC_HOST_TRANSFER_ERROR:
case UVC_HOST_FRAME_BUFFER_OVERFLOW:
    s_cam_disconnected = true;   // uvc_manager_task fecha e reabre o stream
    break;

// 2. Dar um prazo pro stream_handler desistir de um cliente travado
#define STREAM_STALE_TIMEOUT_MS 5000
// dentro do laço de stream_handler: se não chegar frame novo nesse prazo,
// encerra a conexão em vez de esperar pra sempre — libera a única tarefa
// HTTP pra atender o próximo cliente assim que a câmera voltar.
```

Isso resolve os dois lados: a câmera volta a tentar se reconectar sozinha, e
um cliente travado não segura mais a placa inteira refém.

**Ideias adicionais pra tornar isso mais robusto** (nenhuma implementada
ainda):

- **Watchdog de hardware/firmware no nível da task, não só do stream.** Se
  `uvc_manager_task` também travar por algum outro motivo não previsto, nada
  hoje reinicia a placa inteira. Um watchdog do ESP-IDF (`esp_task_wdt`)
  monitorando as tasks críticas seria uma segunda rede de segurança.
- **Separar "ler câmera" de "servir HTTP" com um pequeno ring buffer**, em
  vez de um cliente por vez. Isso elimina de raiz a disputa entre o preview do
  navegador e a gravação do Python (hoje contornada só do lado do frontend,
  pausando o `<img>` antes de gravar — ver `frontend/README.md`), e deixaria
  de exigir "um espectador por placa" como regra.
- **Endpoint de saúde** (`/health` ou um campo no `/`) relatando há quanto
  tempo o último frame chegou e quantos erros USB ocorreram — o dashboard
  poderia mostrar isso no dia da apresentação, em vez de só descobrir pelo
  timeout de gravação.
- **Reconexão com backoff no lado do PC** (tanto no preview do navegador
  quanto em `capture/camera_source.py`), hoje ausente dos dois lados — nenhum
  dos dois tenta de novo sozinho se a conexão cair no meio.
- **Reconsiderar a webcam USB UVC genérica** por um módulo de câmera nativo
  (ex.: OV2640/OV5640 num ESP32-CAM, como no projeto de exemplo
  [`ESP32-SMART-HOME-AUTOMATION`](https://github.com/repositorio-code/ESP32-SMART-HOME-AUTOMATION)) —
  tiraria toda a camada USB host/UVC (a fonte do problema) do caminho,
  trocando por uma interface de câmera paralela/I2C bem mais simples e
  madura, ao custo de perder a flexibilidade de usar qualquer webcam UVC
  pronta.
- **Plano B pra demonstração ao vivo:** o pipeline já suporta processar vídeo
  pré-gravado em vez de câmera ao vivo
  (`python -m pipeline.run_session process <id> --template <foto>` — ver
  [`vision/README.md`](../vision/README.md#rodando)) exatamente pra isso: se
  o Wi-Fi do local da apresentação for incerto, gravar os dois vídeos de
  referência com antecedência e processá-los ao vivo na tela (mostrando o
  pipeline rodando de verdade) é um plano B seguro enquanto o item acima não
  for resolvido.

## Solução de problemas

| Sintoma | Causa provável | O que fazer |
|---|---|---|
| `PSRAM chip is not connected, or wrong PSRAM line mode` e depois `ESP_ERR_NO_MEM` em `esp_wifi_init` | PSRAM configurada como Quad num módulo N16R8 (Octal) | `CONFIG_SPIRAM_MODE_OCT=y`, apagar o `sdkconfig` e recompilar do zero |
| `ENUM: Configuration descriptor larger than control transfer max length` | Buffer de controle USB pequeno demais para o descriptor da webcam | `CONFIG_USB_HOST_CONTROL_TRANSFER_MAX_SIZE=1024` (ou 2048/4096) |
| Webcam sem LED / não detectada | A porta OTG não fornece 5 V | Fechar o jumper USB-OTG da placa ou usar hub USB alimentado |
| `uvc_host_stream_open` falha com `ESP_ERR_NOT_FOUND` | A câmera não oferece MJPEG nessa resolução/fps | Ajustar `UVC_WIDTH/HEIGHT/FPS` conforme o `v4l2-ctl` |
| Funciona pelo IP, mas o `.local` não abre | O PC não resolve mDNS | Instalar `avahi-daemon` e `libnss-mdns`; testar com `getent hosts` |
| Página fica "carregando" e não mostra o vídeo | Outro cliente já está no `/stream` da mesma placa, ou a câmera não está entregando frames | Fechar outras abas/dashboards e parar qualquer gravação em andamento (`vision/capture`); testar com `curl -m 5 -s http://<ip>/stream \| wc -c` (0 = sem frames) |
| Vídeo travando com duas câmeras | Wi-Fi saturado ou envio em muitos pacotes pequenos | Reduzir resolução/fps, PC no cabo, `CONFIG_LWIP_TCP_SND_BUF_DEFAULT=32768`, `CONFIG_FREERTOS_HZ=1000` |
| Aviso `phy_init: calibration data MAC check failed` | O primeiro byte do MAC lido mudou entre boots | Inofensivo: a placa recalibra o rádio. O nome mDNS usa só os dois últimos bytes e não é afetado |
| `Error: device reports readiness to read` no topo do monitor | O monitor reiniciando a placa pela USB | Pode ignorar |
| Câmera para de responder depois de um tempo ao vivo; só volta desligando e religando a placa | Erro de transferência USB (`UVC_HOST_TRANSFER_ERROR`/`_FRAME_BUFFER_OVERFLOW`) nunca aciona a reabertura do stream, e o cliente preso no `/stream` trava a única tarefa HTTP pra sempre | Ver [diagnóstico completo e correção](#travamento-de-câmera-ao-vivo-diagnóstico-e-correção) acima — correção já escrita, falta regravar nas placas |

## Modelo 3D com suporte para as cameras e passadores de fios

[![Suporte dos Óculos NeuroEYE](docs/imagens/suporte_oculos.png)](hardware/3d/suporte_oculos.stl)

*Clique na imagem acima para abrir e girar o modelo 3D interativo (`.stl`) diretamente no GitHub.*

## Estrutura do repositório (resumo)

```
NeuroEYE/
└── Firmware/
    ├── main/main.c           # câmera UVC, Wi-Fi/portal, mDNS e servidor HTTP
    ├── sdkconfig.defaults    # ajustes de PSRAM, flash, USB e rede
    └── CMakeLists.txt

```

_Ajuste esta árvore para refletir a organização real do seu repositório._
