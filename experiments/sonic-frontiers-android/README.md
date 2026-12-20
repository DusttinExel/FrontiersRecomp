# Sonic Frontiers (Switch) no Android — experimento com o nxnative

Port experimental de **Sonic Frontiers** (Switch, build `432d4198d8c563c5e5c2f669410ea643`) para Android, feito em cima do **SXSG Native / nxnative** (MIT, © seedds). Este repositório contém **apenas as nossas mudanças e scripts**. Não contém o jogo, keys, shaders extraídos nem nenhum arquivo do jogo.

## Estado (15/12/2026)
- Abre o menu e a primeira fase no Samsung A057M (Snapdragon 680, Adreno 610).
- Fase visivel desde a correcao NaN guard (teste16); FPS baixo (~4-5).
- Falta: FPS, escala de resolucao 3D propria do Frontiers.

## Conteúdo
- `profile/01004AD014BF0000/`: perfil provisório do jogo (`game.tsv`, `android.tsv`), usado com `DM_GAMES_DIR`.
- `patches/nxnative-frontiers.patch`: mudanças no nxnative (`diff -ruN`).
  - `gfx_vk_shader.c`: copia o código do shader no `SetShaders`, para capturar shaders que o jogo sobrescreve.
  - `loader.c`: patch de resolução **experimental** (6 endereços; ainda não muda o 3D).
- `scripts/`: leitura do `NeedleShader.pac` (PACx 403), pareamento dos shaders (`split_frontiers.py`), testes de tradução e scripts de montagem do APK (`mk*.sh`).

## Como usar (resumo)
1. Baixe o SXSG Native / nxnative original e aplique o patch na pasta `nxnative`.
2. Extraia o ExeFS/RomFS do **seu próprio** jogo com as **suas** keys.
3. Gere o bundle com `shader_vk.py` (use `--capture` com os `.bin` salvos pelo app em `captured_shaders`).
4. Monte o APK com `mkapk.py` (veja `scripts/mk7.sh`; os caminhos são do autor e precisam ser ajustados).

## Aviso
Projeto de fãs, sem afiliação com a SEGA, a Nintendo ou o autor do nxnative. Use apenas com cópias do jogo que você tem direito de usar.
