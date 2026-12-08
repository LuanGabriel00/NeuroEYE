# NeuroEYE — Sistema Binocular de Rastreamento Ocular de Baixo Custo

Plataforma aberta de **eye-tracking** (rastreamento ocular) e captura de cena baseada em **ESP32-S3** e webcams **USB UVC**, projetada para aquisição binocular sem fio, sincronização de quadros em tempo real e análise pupilar em computador.

> **Autores:** Gabrieli Jorge Barbosa, Luan Gabriel e Nycollas Moretz Sohn Goncalves Ramos da Silva · **Licença:** MIT License

---

## Sumário

- [Visão Geral e Objetivos](#visão-geral-e-objetivos)
- [Funcionalidades](#funcionalidades)
- [Stack Tecnológica](#stack-tecnológica)
- [Modelo 3D e Estrutura Mecânica](#modelo-3d-e-estrutura-mecânica)
- [Arquitetura do Sistema](#arquitetura-do-sistema)
- [Como Executar](#como-executar)
- [Exemplo de Funcionamento](#exemplo-de-funcionamento)
- [Limitações Conhecidas e Diagnóstico de Problemas](#limitações-conhecidas-e-diagnóstico-de-problemas)
  - [Câmera ao vivo falhou durante a apresentação](#câmera-ao-vivo-falhou-durante-a-apresentação)
  - [Métricas clínicas ainda sem limiar definido](#métricas-clínicas-ainda-sem-limiar-definido)
  - [Precisão de rastreamento é uma métrica grosseira (esquerda/direita, não posição exata)](#precisão-de-rastreamento-é-uma-métrica-grosseira-esquerdadireita-não-posição-exata)
  - [Limitações de rede e hardware das placas](#limitações-de-rede-e-hardware-das-placas)

---

## Visão Geral e Objetivos

O **NeuroEYE** nasceu com o objetivo de oferecer uma alternativa acessível, modular e reprodutível aos sistemas comerciais de rastreamento ocular, voltada para triagem neurológica precoce em bebês. A arquitetura desacopla a captura embarcada do processamento pesado:

- **Captura embarcada leve e sem fio:** dois módulos **ESP32-S3** montados na estrutura dos óculos capturam o fluxo de vídeo do olho e do campo de visão (cena), transmitindo os quadros em MJPEG via Wi-Fi com descoberta automática por mDNS.
- **Sincronização e processamento no PC:** o computador recebe os dois fluxos independentes, realiza o emparelhamento temporal dos quadros e executa os algoritmos de detecção de pupila, calibração e visualização.
- **Hardware reprodutível:** estrutura mecânica modelada para impressão 3D e eletrônica baseada em módulos comerciais de fácil acesso.

## Funcionalidades

- **Captura binocular sem fio** — duas câmeras independentes (olho + cena), cada uma num ESP32-S3 próprio, com nome mDNS estável (`eye-cam-XXXX.local`) mesmo trocando de rede.
- **Sincronização por horário real de chegada** — em vez de assumir um fps fixo (que divergiria entre as duas placas ao longo de uma sessão por causa do jitter de Wi-Fi), cada frame é carimbado com o horário real em que chegou no PC.
- **Classificação do olhar com iCatcher+** — modelo publicado, treinado especificamente para o olhar de bebês (`left`/`right`/`away`/sem detecção), rodando sobre o vídeo da câmera do olho.
- **Rastreamento do objeto por cor** — encontra o brinquedo/objeto de referência na câmera de cena pela matiz (HSV) de uma foto de referência, sem precisar de um modelo de ML treinado.
- **Dashboard web (NeuroTrack)** — cadastro de pacientes, início/acompanhamento de sessão, gráfico "olho vs. objeto", métricas da sessão e relatório em PDF, tudo autenticado por login de médica.
- **Dois modos de sessão, mesmo pipeline** — gravação ao vivo com as câmeras reais (`live-record`) ou processamento de vídeo já gravado (`process`), úteis tanto para o uso clínico quanto para testes/demonstrações sem depender de hardware.
- **Empacotamento desktop opcional** — o dashboard também roda como app Windows (Electron + instalador NSIS), para uso numa máquina dedicada sem precisar abrir navegador manualmente.
- **Pipeline experimental de projeção contínua do olhar** (branch `gaze-projection`) — estima uma posição contínua do olhar a partir da íris, em vez das 3 categorias do iCatcher+ (ver [limitação abaixo](#precisão-de-rastreamento-é-uma-métrica-grosseira-esquerdadireita-não-posição-exata)).

## Stack Tecnológica

| Camada | Tecnologias |
|---|---|
| **Firmware** (`Firmware/`) | ESP-IDF 6.x (C), ESP32-S3, USB Host UVC, mDNS, FreeRTOS |
| **Visão computacional** (`vision/`) | Python, OpenCV, iCatcher+ (PyTorch), pytest |
| **Dashboard** (`frontend/`) | Next.js 16 / React 19 / Tailwind v4, Prisma ORM 7 (`@prisma/adapter-pg`), PostgreSQL, JWT (`jose`) + `bcryptjs` |
| **Desktop** | Electron + `electron-builder` (instalador NSIS para Windows) |
| **Hardware** (`Hardware/`) | Estrutura 3D impressa (óculos + suporte de câmeras), webcams USB UVC comerciais |

## Modelo 3D e Estrutura Mecânica

A estrutura dos óculos e o suporte das câmeras estão modelados em `Hardware/` (`.stl` para impressão, `.blend` para edição):

- [`Hardware/oculos_neuroeye.stl`](Hardware/oculos_neuroeye.stl) — clique para abrir no visualizador 3D nativo do GitHub (com rotação e zoom).
- Suporte de câmeras e passadores de fio: ver [`Firmware/README.md`](Firmware/README.md#modelo-3d-com-suporte-para-as-cameras-e-passadores-de-fios).

## Arquitetura do Sistema

```mermaid
flowchart LR
    subgraph Óculos [Módulo Vestível — Óculos 3D]
        C1[Câmera Olho<br/>USB UVC] --> E1[ESP32-S3 #1<br/>eye-cam-XXXX.local]
        C2[Câmera Cena<br/>USB UVC] --> E2[ESP32-S3 #2<br/>eye-cam-YYYY.local]
    end

    E1 -- "Wi-Fi / HTTP MJPEG" --> PC
    E2 -- "Wi-Fi / HTTP MJPEG" --> PC

    subgraph Estação [Processamento — PC]
        PC[Sincronização &<br/>Detecção de Pupila] --> UI[Interface Web /<br/>Visualização]
    end
```

## Como Executar

Cada módulo tem seu próprio guia completo de instalação, configuração e uso — comece por eles:

- [`Firmware/README.md`](Firmware/README.md) — gravar o firmware nas placas ESP32-S3 (toolchain, `sdkconfig`, Wi-Fi, solução de problemas).
- [`vision/README.md`](vision/README.md) — ambiente Python do pipeline de visão computacional, e como rodar uma sessão (ao vivo ou com vídeo já gravado).
- [`frontend/README.md`](frontend/README.md) — subir o dashboard NeuroTrack (banco, variáveis de ambiente, `npm run dev`) e o **passo a passo com prints** de como usar cada tela.

Ordem recomendada para rodar o sistema completo pela primeira vez: firmware nas placas → ambiente do `vision/` configurado → dashboard (`frontend/`) no ar → cadastrar um paciente e iniciar uma sessão pelo dashboard.

## Exemplo de Funcionamento

Fluxo de ponta a ponta, do cadastro ao resultado (prints completos de cada tela em [`frontend/README.md`](frontend/README.md#como-usar-passo-a-passo-com-prints)):

1. A médica cadastra o paciente ("bebê") no dashboard — nome, data de nascimento, gênero, responsável.
2. Abre o perfil do paciente e inicia uma **Nova Sessão**: sobe uma foto do objeto de referência e aperta **Iniciar Gravação** — as duas câmeras dos óculos gravam o olho e a cena ao mesmo tempo.
3. Ao apertar **Parar Gravação**, o pipeline (`vision/`) roda sozinho: iCatcher+ classifica o olhar frame a frame, o rastreador de objeto acha a posição do brinquedo na cena, e os dois são combinados numa série temporal.
4. O resultado aparece na tela da sessão: gráfico "Posição do Objeto vs. Posição do Olhar", percentual de rastreamento e relatório em PDF pra baixar.

![Resultado de uma sessão no dashboard NeuroTrack, com o gráfico olho vs. objeto](docs/imagens/resultados_sessao.jpg)

Esse mesmo fluxo funciona sem as câmeras físicas: o pipeline aceita vídeo já gravado no lugar da captura ao vivo (`python -m pipeline.run_session process <id> --template <foto>` — ver [`vision/README.md`](vision/README.md#rodando)), o que foi usado como *plano B* na apresentação do projeto (ver limitação abaixo).

## Limitações Conhecidas e Diagnóstico de Problemas

### Câmera ao vivo falhou durante a apresentação

Na apresentação do projeto, a gravação ao vivo pelas duas câmeras ESP32-S3
parou de funcionar — a tela de sessão (`frontend/`) ficou mostrando "Sem
sinal" nas duas câmeras, e não foi possível alimentar o pipeline de visão com
vídeo ao vivo pra mostrar o resultado na hora. Diagnóstico completo:

![Tela de nova sessão mostrando "Sem sinal" nas duas câmeras](docs/imagens/nova_sessao_sem_sinal.jpg)

**O que de fato aconteceu, em ordem:**

1. **A câmera trava e não volta sozinha.** Um erro de transferência USB
   (comum em placas ESP32-S3 com webcam UVC genérica, e mais provável em Wi-Fi
   com mais gente/interferência — exatamente o cenário de uma apresentação ao
   vivo, bem diferente do laboratório) nunca era tratado no firmware além de
   um log — nada reabria o stream da câmera, e o cliente HTTP preso esperando
   um frame que nunca chegava travava a única tarefa do servidor web da placa
   pra sempre. Esse é um bug real, encontrado e corrigido durante o projeto —
   ver o diagnóstico técnico completo em
   [`Firmware/README.md`](Firmware/README.md#travamento-de-câmera-ao-vivo-diagnóstico-e-correção).
2. **A correção foi escrita, mas não chegou a ser regravada nas placas.** O
   fix (`Firmware/main/main.c`) ficou pronto e revisado, mas gravar um novo
   firmware no ESP32-S3 físico é um passo manual (`idf.py flash`) que não deu
   tempo de fazer antes da apresentação — então o problema se repetiu
   igualmente depois de "corrigido no código", porque as placas continuavam
   rodando o firmware antigo.
3. **Mesmo sem esse bug, só dá pra ter um espectador por câmera.** O servidor
   HTTP do ESP32 atende um cliente por vez em `/stream`; o preview ao vivo do
   navegador e a gravação de verdade pelo pipeline Python disputam a mesma
   placa. Isso também foi corrigido no frontend (o preview pausa sozinho
   assim que a gravação começa — `frontend/components/LiveSessionPanel.tsx`),
   mas é uma limitação estrutural do firmware atual, não só um detalhe de UI.

**Como contornamos isso na apresentação:** em vez de depender da câmera ao
vivo, gravamos dois vídeos de referência (olho + cena) com antecedência e
processamos esses vídeos já gravados pelo mesmo pipeline
(`python -m pipeline.run_session process <id> --template <foto>` — ver
[`vision/README.md`](vision/README.md#rodando)), simulando a sessão e
mostrando o resultado real na tela de resultados do dashboard. Essa rota é a
mesma usada para testes automatizados e não depende de hardware nenhum —
funcionou como *plano B* confiável.

**Propostas de correção, da mais simples à mais estrutural** (detalhadas em
[`Firmware/README.md`](Firmware/README.md#travamento-de-câmera-ao-vivo-diagnóstico-e-correção)):

1. Mesclar e **regravar nas placas** a correção já escrita (reconectar o
   stream UVC sozinho + timeout no servidor HTTP pra não travar com um
   cliente morto) — o passo mais óbvio que faltou antes da apresentação.
2. Adicionar **watchdog de task** (`esp_task_wdt`) como segunda rede de
   segurança, caso outra tarefa trave por um motivo diferente do já corrigido.
3. **Reconexão automática com backoff** do lado do PC (preview do navegador e
   `capture/camera_source.py`) — hoje nenhum dos dois tenta de novo sozinho.
4. Um **endpoint de saúde** na placa (frames recebidos, erros USB, há quanto
   tempo), pra detectar o problema antes de uma demonstração, não durante.
5. Repensar a camada de captura em si: trocar a webcam USB UVC genérica por
   um módulo de câmera nativo (ex.: ESP32-CAM com OV2640/OV5640, como no
   projeto de exemplo
   [`ESP32-SMART-HOME-AUTOMATION`](https://github.com/repositorio-code/ESP32-SMART-HOME-AUTOMATION))
   elimina de vez a camada USB host/UVC que foi a origem do problema, ao
   custo de menos flexibilidade de hardware.
6. Até que (1)-(5) estejam resolvidos e testados em campo, manter o **plano
   B de vídeo pré-gravado** (usado na apresentação) como caminho oficial e
   documentado para demonstrações, não só um workaround improvisado.

### Métricas clínicas ainda sem limiar definido

O schema do dashboard (`frontend/prisma/schema.prisma`) já guarda as métricas
brutas de cada sessão — `trackingAccuracy`, `avgLatencyMs`, `saccadeCount`,
`fixationDurationMs` — mas **nada no código decide o que é "saudável" ou
"sinalizado" a partir desses números**. O campo `status` da sessão
(`EM_ANDAMENTO` → `CONCLUIDA`) é só o estado do fluxo de gravação; virar
`EM_ANALISE`/`SINALIZADA` é uma decisão manual da médica na tela de
resultados, não algo calculado automaticamente.

**Causa:** definir um limiar clínico exigiria uma base de referência
(sessões de bebês com e sem alteração, validadas por um profissional) que o
projeto não tem — inventar um número sem essa base seria pior do que não ter
limiar nenhum, por dar uma falsa sensação de diagnóstico automático.

**Propostas:**

1. Buscar um pediatra/neurologista parceiro pra definir faixas de referência
   por idade, com base em literatura ou em uma amostra piloto.
2. Coletar um conjunto de sessões rotuladas (confirmadas por um profissional)
   grande o bastante pra derivar um limiar estatisticamente, em vez de
   arbitrário.
3. Enquanto isso não existir, manter a classificação 100% manual (como hoje)
   em vez de expor qualquer "veredito automático" na interface.
4. Deixar explícito no relatório em PDF e na tela de resultados que as
   métricas são indicadores brutos, não um diagnóstico — evitar que a
   interface sugira mais confiança clínica do que o sistema realmente tem.

### Precisão de rastreamento é uma métrica grosseira (esquerda/direita, não posição exata)

O valor mostrado como "Precisão de rastreamento" (`trackingAccuracy`,
calculado em `mapping.gaze_mapper.compute_tracking_percentage`) é a
porcentagem de instantes em que o olho e o objeto estão **do mesmo lado**
(ambos à esquerda ou ambos à direita do centro) — não "o olhar caiu
exatamente sobre o objeto". Essa diferença existe porque o iCatcher+, a via
estável de estimar o olhar hoje, só classifica em 3 categorias
(`left`/`right`/`away`), sem dar uma posição contínua.

**Causa:** iCatcher+ foi publicado e validado como classificador categórico
de olhar de bebês — não como estimador de posição contínua — então qualquer
métrica construída em cima dele herda essa granularidade grosseira. Uma
posição contínua exigiria rastrear a íris e calibrar o deslocamento dela
contra a posição real do objeto, o que é bem mais sensível a ruído e a
head pose.

**Propostas:**

1. Finalizar e validar a abordagem experimental já existente na branch
   `gaze-projection` (`gaze/iris_tracker.py` + `mapping/gaze_calibration.py`
   — ver [`vision/README.md`](vision/README.md#experimental-projeção-do-olhar-branch-gaze-projection)),
   que estima uma posição contínua a partir da íris e calibra contra a
   própria trajetória do objeto rastreado.
2. Antes de promover essa branch a via oficial, validar com mais sessões
   reais que a calibração generaliza entre bebês diferentes — hoje o próprio
   módulo (`mapping/calibration_quality.py`) só confere consistência interna
   (holdout dentro da mesma sessão), não que a calibração vale fora dela.
3. Considerar correção por pose de cabeça caso os óculos desloquem durante a
   sessão (a abordagem atual assume a relação entre as duas câmeras fixa).
4. Até lá, deixar claro na interface (tooltip ou texto de apoio no gráfico de
   resultados) que "precisão" aqui significa "mesmo lado", não "exatamente
   sobre o objeto" — para não ser mal interpretado por quem for ler o
   relatório.

### Limitações de rede e hardware das placas

Várias restrições vêm do firmware/hardware das placas ESP32-S3 e já estão
listadas em detalhe em [`Firmware/README.md`](Firmware/README.md#limitações-conhecidas):

- **Só Wi-Fi 2,4 GHz** — sem suporte a 5 GHz, o que pode ser um problema em
  redes que priorizam ou isolam a banda de 2,4 GHz pra dispositivos IoT.
- **Sem HTTPS nem autenticação no stream da câmera** — aceitável num
  protótipo em rede local de confiança, mas teria que ser revisto antes de
  qualquer uso clínico real fora de um ambiente controlado.
- **mDNS não funciona em redes com isolamento de cliente** (AP isolation),
  comum em Wi-Fi corporativo ou de convidados — exatamente o tipo de rede
  mais provável numa demonstração fora do laboratório.
- **Banda limitada pelo USB Full-Speed do ESP32-S3** (12 Mbps) — na prática
  limita a combinação de resolução e fps das duas câmeras simultâneas (ver
  tabela de parâmetros ajustáveis no `Firmware/README.md`).

**Propostas:**

1. Pro mDNS: permitir configurar o IP das câmeras manualmente no dashboard
   (`NEXT_PUBLIC_EYE_CAMERA_URL`/`NEXT_PUBLIC_SCENE_CAMERA_URL` já existem
   como variáveis de ambiente — falta só uma tela de configuração pra trocar
   isso sem precisar editar `.env` e reiniciar), como alternativa quando o
   nome `.local` não resolver.
2. Pro Wi-Fi/banda: documentar e testar previamente, antes de qualquer
   apresentação fora do laboratório, qual a melhor combinação de
   resolução/fps pra rede do local (ver tabela de parâmetros no
   `Firmware/README.md`) — hoje isso só é descoberto na hora.
3. Pra autenticação/HTTPS: fora do escopo de um protótipo acadêmico numa rede
   confiável, mas é um bloqueio claro para qualquer piloto clínico real —
   vale registrar como requisito antes de sair do laboratório.
