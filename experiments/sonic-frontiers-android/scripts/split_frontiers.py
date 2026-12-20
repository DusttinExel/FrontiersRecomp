# Roda o shader_split original, trocando so o leitor Needle pelo pareamento do Frontiers (PACx 403)
import sys, os, struct, bisect
sys.path.insert(0, os.path.expanduser('~/Downloads/SXSG-Native-1.1/nxnative/dm/gfx/tools'))
import shader_split as S

def needle(d, label):
    def all_of(m):
        out, p = [], d.find(m)
        while p >= 0:
            out.append(p); p = d.find(m, p + 4)
        return out
    G = all_of(S.GFX_MAGIC)
    out, why = [], {}
    for c in all_of(S.CTL_MAGIC):
        if c + 0x708 > len(d): continue
        nc, = struct.unpack_from('<I', d, c + 0x20)
        n, = struct.unpack_from('<I', d, c + 0x704)
        i = bisect.bisect(G, c)
        near = ([G[i]] if i < len(G) else []) + ([G[i-1]] if i else [])
        k = next((g for g in near if 0 <= g - c - nc < 512 or 0 <= c - g - n < 512), None)
        if k is None: why['sem codigo'] = why.get('sem codigo', 0) + 1; continue
        ctl, code = d[c:c + nc], d[k:k + n]
        st = S.sph_stage(code)
        err = 'sem estagio' if not st else S.check(label, st, ctl, code)
        if err: why[str(err)[:80]] = why.get(str(err)[:80], 0) + 1; continue
        out.append((f'{label}#HNSH@{c:#x}', st, ctl, code))
    print(label, len(out), 'pares; descartados', why, flush=True)
    return out

S.needle_shaders = needle
_scan = S.scan_file
def scan_file(args):
    if args[0].endswith("splits.bin"):
        f = needle(open(args[0], "rb").read(), "/splits")
        return args[1], S.uniq_keys(f), set(), {}
    return _scan(args)
S.scan_file = scan_file
if __name__ == '__main__': S.main()
