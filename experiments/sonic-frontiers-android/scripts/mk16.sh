set -e
export DM_GAMES_DIR=$HOME/Downloads/Frontiers/work/games DM_GAME=01004AD014BF0000 DM_TARGET=android PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=$HOME/Downloads/Frontiers/work/pylib
cd $HOME/Downloads/Frontiers/work/nx/dm
python3 android/build.py --game 01004AD014BF0000 --ndk $HOME/.config/nx2android/toolchains/android-ndk-r27c --out $HOME/Downloads/Frontiers/work/host6 --lib --adrenotools --jobs 2 --release
cd $HOME/Downloads/SXSG-Native-1.1
KEY=$(python3 -c "from porter import paths;print(paths.signing_key())" | tail -1)
X=""; for n in libadrenotools libhook_impl libmain_hook libfile_redirect_hook libgsl_alloc_hook; do X="$X --extra-so $HOME/Downloads/Frontiers/work/host6/$n.so"; done
python3 $HOME/Downloads/Frontiers/work/nx/dm/android/apk/mkapk.py $HOME/Downloads/Frontiers/work/host6/libdmhost.so $HOME/Downloads/Frontiers/work/enviar/SonicFrontiers-teste16.apk "$KEY" --package org.nx2a.t01004ad014bf0000 --label "Frontiers Teste" --lib dmhost --version-code 16 --version-name 0.16 --icon $HOME/Downloads/Frontiers/work/icon512.png --landscape --dex $HOME/Downloads/Frontiers/work/java/dex/classes.dex --activity org.nx2a.GameActivity $X
echo PRONTO
