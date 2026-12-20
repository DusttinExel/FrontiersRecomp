#include <stdio.h>
#include "gfx_vk_nanguard.inc"
int main(int argc, char **argv) {
    // usage: ngtest in.spv out.spv   (exit 0 rewritten, 3 not fragment, 4 nothing to guard)
    FILE *f = fopen(argv[1], "rb"); if (!f) return 1; fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
    uint32_t *w = malloc(sz); if (fread(w, 1, sz, f) != (size_t)sz) return 1; fclose(f); uint32_t nw = sz / 4, frag = 0;
    for (uint32_t i = 5; i < nw;) { uint32_t n = w[i] >> 16, op = w[i] & 0xffff; if (!n) break; if (op == 15 && w[i + 1] == 4) frag = 1; if (op == 54) break; i += n; }
    if (!frag) return 3;
    uint32_t onw = 0; uint32_t *o = spv_nan_guard(w, nw, &onw); if (!o) return 4;
    f = fopen(argv[2], "wb"); fwrite(o, 4, onw, f); fclose(f); return 0;
}
