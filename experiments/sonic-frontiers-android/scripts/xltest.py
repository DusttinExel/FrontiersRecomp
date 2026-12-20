import re, struct, bisect, json, os
d = open('splits.bin', 'rb').read()
C = [m.start() for m in re.finditer(bytes.fromhex('34127698'), d)]
G = [m.start() for m in re.finditer(bytes.fromhex('78563412'), d)]
S = {1: 'vs', 2: 'hs', 3: 'ds', 4: 'gs', 5: 'ps'}
pairs = []
for c in C:
    n, = struct.unpack_from('<I', d, c + 0x704)
    nc, = struct.unpack_from('<I', d, c + 0x20)
    i = bisect.bisect(G, c)
    k = next((g for g in ([G[i]] if i < len(G) else []) + ([G[i-1]] if i else []) if 0 <= g - c - nc < 512 or 0 <= c - g - n < 512), None)
    if k is not None:
        st = S.get((struct.unpack_from('<I', d, k + 0x30)[0] >> 10) & 15)
        if st: pairs.append((c, k, n, st))
os.makedirs('xl/in', exist_ok=True)
jobs = []
for x, (c, k, n, st) in enumerate(pairs[::max(1, len(pairs) // 50)][:50]):
    code = d[k:k + n]
    c1o, c1t = struct.unpack_from('<2I', d, c + 0x700)
    p = os.path.abspath(f'xl/in/{x:02d}_{st}.bin')
    open(p, 'wb').write(code[0x30:])
    jobs.append({'key': f'{x:02d}_{st}', 'stage': st, 'code': p, 'tex': {}, 'img': {}, 'attr': {}, 'fout': {}, 'c1': code[c1o:c1t].hex()})
json.dump(jobs, open('xl/jobs.json', 'w'))
print(len(pairs), 'pares,', len(jobs), 'no teste')
