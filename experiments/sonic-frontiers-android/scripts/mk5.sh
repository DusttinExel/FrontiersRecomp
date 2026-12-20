set -e
javac -source 8 -target 8 -classpath $HOME/Android/Sdk/platforms/android-36/android.jar -d $HOME/Downloads/Frontiers/work/java/classes $HOME/Downloads/SXSG-Native-1.1/nxnative/dm/android/java/org/nx2a/*.java
$HOME/Android/Sdk/build-tools/36.0.0/d8 --min-api 29 --lib $HOME/Android/Sdk/platforms/android-36/android.jar --output $HOME/Downloads/Frontiers/work/java/dex $(find $HOME/Downloads/Frontiers/work/java/classes -name '*.class')
cd $HOME/Downloads/SXSG-Native-1.1
KEY=$(PYTHONDONTWRITEBYTECODE=1 python3 -c "from porter import paths;print(paths.signing_key())" | tail -1)
X=""; for n in libadrenotools libhook_impl libmain_hook libfile_redirect_hook libgsl_alloc_hook; do X="$X --extra-so $HOME/Downloads/Frontiers/work/host/$n.so"; done
DM_GAMES_DIR=$HOME/Downloads/Frontiers/work/games DM_GAME=01004AD014BF0000 PYTHONDONTWRITEBYTECODE=1 python3 nxnative/dm/android/apk/mkapk.py $HOME/Downloads/Frontiers/work/host/libdmhost.so $HOME/Downloads/Frontiers/work/enviar/SonicFrontiers-teste5.apk "$KEY" --package org.nx2a.t01004ad014bf0000 --label "Frontiers Teste" --lib dmhost --version-code 5 --version-name 0.5 --landscape --dex $HOME/Downloads/Frontiers/work/java/dex/classes.dex --activity org.nx2a.GameActivity $X
echo PRONTO
