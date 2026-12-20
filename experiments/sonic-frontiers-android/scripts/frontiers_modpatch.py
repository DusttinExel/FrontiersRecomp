#!/usr/bin/env python3
"""Gera o patch compacto (SXMP) do Sonic Frontiers: so main + sdk. Nenhum codigo original do jogo vai no arquivo.
Uso: frontiers_modpatch.py <ExeFS original (main, sdk)> <pasta com main.patched.bin etc> <saida frontiers_mods.bin>"""
import sys, types
from pathlib import Path
import zstandard
# a ferramenta original usa o modulo 'compression.zstd' (Python 3.14): fornecemos um equivalente
comp = types.ModuleType('compression'); z = types.ModuleType('compression.zstd')
z.compress = lambda data, level=19: zstandard.ZstdCompressor(level=level).compress(data)
z.decompress = lambda data: zstandard.ZstdDecompressor().decompress(data, max_output_size=1 << 31)
comp.zstd = z; sys.modules['compression'] = comp; sys.modules['compression.zstd'] = z
sys.path.insert(0, str(Path(__file__).resolve().parent / 'nx/dm/android/tools'))
import make_sxsg_modpatch as mp

exefs, mods, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
MODS = ("main", "sdk")
mp.MODULES = MODS
pairs = [(m, (exefs / m).read_bytes(), mods) for m in MODS]
summary = mp.generate_sxmp(pairs, out, zstd_level=19)
blob = out.read_bytes()
for m in MODS:
    rebuilt, aux = mp.apply_sxmp(blob, (exefs / m).read_bytes(), m)
    assert rebuilt == (mods / f"{m}.patched.bin").read_bytes(), f"{m}.patched.bin NAO confere"
    for k, v in aux.items(): assert v == (mods / k).read_bytes(), f"{k} NAO confere"
print(f"OK: {out} ({out.stat().st_size} bytes) reconstroi main+sdk exatamente")
for k, v in summary.items(): print(' ', k, v)
