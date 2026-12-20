import struct, re, lz4.block as L
d = open('shader/RomFS/raw/NeedleShader.pac', 'rb').read()
u = lambda b, o: struct.unpack_from('<I', b, o)[0]
def dec(off, chunks):
    out = b''
    for c, n in chunks:
        out += L.decompress(d[off:off + c], uncompressed_size=n); off += c
    return out
root = dec(u(d, 16), [(u(d, 52 + i*8), u(d, 56 + i*8)) for i in range(u(d, 48))])
open('root.pac', 'wb').write(root)
splits = b''
for m in re.finditer(rb'NeedleShader\.pac\.\d+\0', root):
    q = struct.pack('<Q', m.start()); e = root.find(q)
    if e < 0: continue
    comp, unc, off, n = struct.unpack_from('<4I', root, e + 8)
    t = struct.unpack_from('<Q', root, e + 24)[0]
    s = dec(off, [(u(root, t + i*8), u(root, t + i*8 + 4)) for i in range(n)])
    print(m.group()[:-1].decode(), len(s)); splits += s
open('splits.bin', 'wb').write(splits)
all_ = root + splits
for k in [b'DKSH', b'BNSH', b'grsc', b'FNSH', b'NVNc', b'NVN', b'GLSL', b'SPIR', b'\x03\x02\x23\x07', b'\x34\x12\x76\x98']:
    print(k, all_.count(k))
names = re.findall(rb'[A-Za-z0-9_]{3,}\.(?:vib|pixel|vertex|compute|shader[a-z-]*|cs|ps|vs)\b', all_)
ext = sorted({n.split(b'.')[-1] for n in names})
print(len(names), ext, names[:8])
print(sorted(set(re.findall(rb'ResNeedle\w+|hh::needle::\w+', all_)))[:20])
