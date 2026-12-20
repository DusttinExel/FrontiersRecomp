import sys
p=sys.argv[1]; s=open(p).read()
fn='''
// DEBUG (Frontiers port): DM_VK_SNAP_IDS=334,335,... DM_VK_SNAP_FRAME=2300: at that present, writes the content of those texture ids to $DM_ROOT/snap_<id>_<w>x<h>_f<fmt>.raw
void mtl_read_texels(const tex_t *t, unsigned level, unsigned layer0, const NVNcopyRegion *r, uint8_t *dst, size_t row, size_t img);
static void snap_dump(uint64_t n) {
    static int init, nid, ids[24]; static uint64_t frame;
    if (!init) { init = 1; const char *e = getenv("DM_VK_SNAP_IDS"), *f = getenv("DM_VK_SNAP_FRAME"); frame = f ? strtoull(f, 0, 10) : 2300;
        while (e && *e && nid < 24) { char *nx; long v = strtol(e, &nx, 10); if (nx == e) break; ids[nid++] = (int)v; e = *nx == ',' ? nx + 1 : nx; } }
    if (!nid || n != frame) return;
    for (int i = 0; i < nid; i++) {
        const view_t *v = NULL; const tex_t *t = NULL;
        if (!vk_tex_by_id(ids[i], &v, &t) || !t) { VKLOG("snap: texture id %d not registered", ids[i]); continue; }
        const vkfmt_t *f = vk_fmt(t->d.format); unsigned bpb = f && f->bpb ? f->bpb : 4;
        size_t row = (size_t)t->d.width * bpb, sz = row * t->d.height; uint8_t *buf = calloc(1, sz); if (!buf) continue;
        NVNcopyRegion r = {0, 0, 0, (int)t->d.width, (int)t->d.height, 1};
        mtl_read_texels(t, 0, 0, &r, buf, row, sz);
        const char *root = getenv("DM_ROOT"); char path[1024];
        snprintf(path, sizeof path, "%s/snap_%d_%ux%u_f%x.raw", root ? root : ".", ids[i], (unsigned)t->d.width, (unsigned)t->d.height, (unsigned)t->d.format);
        FILE *fp = fopen(path, "wb"); if (fp) { fwrite(buf, 1, sz, fp); fclose(fp); VKLOG("snap: wrote %s (%zu bytes)", path, sz); } else VKLOG("snap: cannot write %s", path);
        free(buf);
    }
}
'''
a='static uint64_t g_presents;\n'
assert s.count(a)==1; s=s.replace(a,a+fn)
b='    uint64_t n = ++g_presents;\n'
assert s.count(b)==2; s=s.replace(b,b+'    snap_dump(n);\n')
open(p,'w').write(s); print('ok')
