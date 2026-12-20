cd ~/Downloads/Frontiers/work
ok=0; bad=0; skip=0; none=0; : > ngall.bad
find tmp -name '*.spv' | awk -F/ '!s[$NF]++' > ngall.list
total=$(wc -l < ngall.list)
for s in $(cat ngall.list); do
  ./ngtest $s /tmp/ng_all.spv; r=$?
  if [ $r = 0 ]; then
    if spirv-val --target-env vulkan1.2 /tmp/ng_all.spv >/dev/null 2>&1; then ok=$((ok+1)); else bad=$((bad+1)); echo "$s" >> ngall.bad; fi
  elif [ $r = 3 ]; then skip=$((skip+1)); else none=$((none+1)); fi
  echo "de $total: ok=$ok bad=$bad nao_fragment=$skip sem_saida=$none" > ngall.status
done
echo "FIM de $total: ok=$ok bad=$bad nao_fragment=$skip sem_saida=$none" > ngall.status
