// Retype vertex inputs to the fetch format, then bitcast loads back to the guest register type.
// UINT8 -> SINT32 must zero-extend before reinterpretation; changing the fetch to SINT8 would sign-extend.
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
typedef struct { uint32_t op, a, b; } spv_vtype;
// Three scalar kinds, each scalar or vec2/3/4, plus one Input pointer per type.
enum { SPV_VERTEX_TYPES = 3 * 4 * 2 };
static uint32_t spv_vflip(uint32_t t, uint32_t old, spv_vtype *ty, uint32_t *bound, uint32_t *dec, uint32_t *nd, unsigned plane) {
    if (t >= old) return 0;
    spv_vtype k = ty[t];
    if ((k.op == 21 || k.op == 22) && k.a == 32) {
        if (!plane && k.op == 21) k.b ^= 1;
        else if (plane == 3) k = (spv_vtype){22,32,0};
        else if (plane) k = (spv_vtype){21,32,plane == 2};
        else return 0;
    }
    else if (k.op == 23 && k.b >= 2 && k.b <= 4) { k.a = spv_vflip(k.a, old, ty, bound, dec, nd, plane); if (!k.a) return 0; }
    else if (k.op == 32 && k.a == 1) { k.b = spv_vflip(k.b, old, ty, bound, dec, nd, plane); if (!k.b) return 0; }
    else return 0;
    for (uint32_t i = 1; i < *bound; i++) if (ty[i].op == k.op && ty[i].a == k.a && ty[i].b == k.b) return i;
    if (*bound - old >= SPV_VERTEX_TYPES) return 0;
    uint32_t id = (*bound)++; ty[id] = k;
    dec[(*nd)++] = (k.op == 22 ? 3u : 4u) << 16 | k.op; dec[(*nd)++] = id; dec[(*nd)++] = k.a; if (k.op != 22) dec[(*nd)++] = k.b;
    return id;
}
static uint32_t *spv_vertex_signedness(const uint32_t *w, uint32_t nw, uint64_t mask, uint32_t *onw) {
    if (nw < 5 || !mask || !w[3] || w[3] > nw * 4) return NULL;
    uint32_t old = w[3], bound = old, fn = nw, nd = 0, no = 5;
    if (old > UINT32_MAX - SPV_VERTEX_TYPES) return NULL;
    spv_vtype *ty = calloc(old + SPV_VERTEX_TYPES, sizeof *ty);
    uint8_t *loc = calloc(old, sizeof *loc);
    uint32_t *changed = calloc(old, sizeof *changed), *bc_src = calloc(old, sizeof *bc_src), *bc_ty = calloc(old, sizeof *bc_ty);
    uint32_t dec[4 * SPV_VERTEX_TYPES], *out = NULL;
    uint32_t loads = 0;
    if (!ty || !loc || !changed || !bc_src || !bc_ty) goto fail;
    for (uint32_t i = 5; i < nw;) {
        uint32_t n = w[i] >> 16, op = w[i] & 65535;
        if (!n || i + n > nw) goto fail;
        if (op == 54) { fn = i; break; }
        if ((op == 21 || op == 23 || op == 32) && n == 4 && w[i+1] < old) ty[w[i+1]] = (spv_vtype){op,w[i+2],w[i+3]};
        if (op == 22 && n == 3 && w[i+1] < old) ty[w[i+1]] = (spv_vtype){22,w[i+2],0};
        if (op == 71 && n == 4 && w[i+2] == 30 && w[i+1] < old && w[i+3] < 16) {
            for (unsigned plane = 0; plane < 4; plane++)
                if ((mask >> (16 * plane + w[i+3])) & 1) loc[w[i+1]] = plane + 1;
        }
        i += n;
    }

    for (uint32_t i = 5; i < fn;) {
        uint32_t n = w[i] >> 16, op = w[i] & 65535;
        if (op == 59) {
            if (n < 4 || w[i+2] >= old) goto fail;
            if (w[i+3] == 1 && loc[w[i+2]]) {
                uint32_t p = spv_vflip(w[i+1], old, ty, &bound, dec, &nd, loc[w[i+2]] - 1);
                if (!p) goto fail;
                changed[w[i+2]] = p;
            }
        }
        i += n;
    }
    // Access-chain pointer types also need flipping; discover these before emitting the declarations.
    for (uint32_t i = fn; i < nw;) {
        uint32_t n = w[i] >> 16, op = w[i] & 65535;
        if (!n || i+n > nw) goto fail;
        if ((op == 65 || op == 66) && (n < 4 || w[i+2] >= old)) goto fail;
        if (op == 61 && n >= 4 && w[i+3] < old && changed[w[i+3]]) loads++;
        if ((op == 65 || op == 66) && n >= 4 && w[i+3] < old && changed[w[i+3]]) {
            loc[w[i+2]] = loc[w[i+3]];
            uint32_t p = spv_vflip(w[i+1], old, ty, &bound, dec, &nd, loc[w[i+2]] - 1); if (!p) goto fail;
            changed[w[i+2]] = p;
        }
        i += n;
    }
    // Each rewritten load adds exactly one four-word OpBitcast.
    uint64_t words = (uint64_t)nw + nd + 4ull * loads;
    if (words > UINT32_MAX || words > SIZE_MAX / sizeof *out || loads > UINT32_MAX - bound) goto fail;
    out = malloc(words * sizeof *out);
    if (!out) goto fail;
    memcpy(out, w, 20);
    for (unsigned variables = 0; variables <= 1; variables++) {
        if (variables) { memcpy(out + no, dec, nd * 4); no += nd; }
        for (uint32_t i = 5; i < fn;) {
            uint32_t n = w[i] >> 16, op = w[i] & 65535;
            if ((op == 59) == variables) {
                memcpy(out + no, w + i, n * 4);
                if (variables && changed[w[i+2]]) out[no+1] = changed[w[i+2]];
                no += n;
            }
            i += n;
        }
    }
    for (uint32_t i = fn; i < nw;) {
        uint32_t n = w[i] >> 16, op = w[i] & 65535, at = no;
        memcpy(out + no, w + i, n * 4); no += n;
        if (op == 124 && n == 4 && w[i+3] < old && bc_src[w[i+3]]) {
            if (w[i+1] == bc_ty[w[i+3]]) out[at] = (4u << 16) | 83u;
            out[at + 3] = bc_src[w[i+3]];
        }
        if ((op == 65 || op == 66) && changed[w[i+2]]) out[at+1] = changed[w[i+2]];
        if (op == 61 && n >= 4 && w[i+3] < old && changed[w[i+3]]) {
            uint32_t value = bound++, nt = ty[changed[w[i+3]]].b;
            out[at+1] = nt; out[at+2] = value;
            out[no++] = 4u << 16 | 124; out[no++] = w[i+1]; out[no++] = w[i+2]; out[no++] = value;
            if (w[i+2] < old) { bc_src[w[i+2]] = value; bc_ty[w[i+2]] = nt; }
        }
        i += n;
    }
    out[3] = bound; *onw = no;
    free(ty); free(loc); free(changed); free(bc_src); free(bc_ty); return out;
fail:
    free(ty); free(loc); free(changed); free(bc_src); free(bc_ty); free(out); return NULL;
}
