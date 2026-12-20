set -e
W=$HOME/Downloads/Frontiers/work; L=$HOME/Downloads/Frontiers/FrontierLauncher
cd $HOME/Downloads/SXSG-Native-1.1
KEY=$(PYTHONDONTWRITEBYTECODE=1 python3 -c "from porter import paths;print(paths.signing_key())" | tail -1)
X=""; for n in libadrenotools libhook_impl libmain_hook libfile_redirect_hook libgsl_alloc_hook; do X="$X --extra-so $W/host7/$n.so"; done
DM_GAMES_DIR=$W/games DM_GAME=01004AD014BF0000 PYTHONDONTWRITEBYTECODE=1 python3 $W/nx/dm/android/apk/mkapk.py $W/host7/libdmhost.so $W/enviar/SonicFrontiers-Launcher.apk "$KEY" \
  --package org.nx2a.frontiers --label "Sonic Frontiers Native" --lib dmhost --landscape --release \
  --version-code 17 --version-name 1.0 --icon $W/icon512.png \
  --setup-launcher --dex $W/java2/dex/classes.dex --activity org.nx2a.GameActivity $X \
  --asset "launcher/Background.jpeg=$L/Background.jpeg" --asset "launcher/Bordas brancas.png=$L/Bordas brancas.png" --asset "launcher/logo.png=$L/logo.png" \
  --asset "patches/frontiers_mods.bin=$W/launcher_out/frontiers_mods.bin" --asset "shaders/frontiers.dmsv=$W/enviar/shaders.dmsv"
echo PRONTO
