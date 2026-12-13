"""Exercise spv_mali_ubo_to_ssbo on synthetic and real SXSG SPIR-V modules."""
import os, shutil, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHADER_C = ROOT / "nxnative" / "dm" / "android" / "gfx_vk_shader.c"


def extract_fn(src: str, sig: str) -> str:
    start = src.index(sig)
    brace = src.index("{", start)
    depth = 0
    for i in range(brace, len(src)):
        if src[i] == "{":
            depth += 1
        elif src[i] == "}":
            depth -= 1
            if depth == 0:
                return src[start : i + 1]
    raise RuntimeError(f"Unclosed {sig}")


HARNESS = r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

enum { VQ_MALI_UBO_DYN_COMP = 0, RD_UBO = 0, RD_SSBO = 1, RK_CBUF = 0 };
static int g_quirk = 1;
static int vk_quirk(int q) { (void)q; return g_quirk; }
#define VKLOG(...) ((void)0)

typedef struct { uint8_t kind, desc, dim, flags; uint16_t binding, count; int16_t reg; uint8_t samp, fmt; int32_t off, samp_arg; } dmsv_bind;
typedef struct { int nbind; const dmsv_bind *b; uint64_t ubo_as_ssbo; } vkshader_t;
static struct { struct { struct { uint32_t maxPerStageDescriptorStorageBuffers; } limits; } props; } V = { .props = { .limits = { 32 } } };

__FUNCS__

static void verify_spv_ssbo(const uint32_t *w, uint32_t nw, uint32_t expect_ssbo_vars, uint32_t expect_ubo_vars) {
    assert(nw >= 5 && w[0] == 0x07230203u && w[1] >= 0x00010300u && w[3] > 0);
    uint32_t bound = w[3], fn = 0;
    uint32_t *ptr_sc = calloc(bound, sizeof *ptr_sc);
    uint32_t *ptr_pt = calloc(bound, sizeof *ptr_pt);
    uint8_t *nonwritable = calloc(bound, 1);
    uint8_t *is_const = calloc(bound, 1);
    uint32_t *var_sc = calloc(bound, sizeof *var_sc);
    uint32_t *ptr_root_sc = calloc(bound, sizeof *ptr_root_sc);
    int seen_type_or_var = 0;
    uint32_t ssbo_vars = 0, ubo_vars = 0;
    for (uint32_t i = 5; i < nw;) {
        uint32_t n = w[i] >> 16, op = w[i] & 0xffffu;
        assert(n >= 1 && i + n <= nw);
        if (op == 54) { if (!fn) fn = i; }
        else if (!fn) {
            if ((op >= 19 && op <= 52) || op == 59) seen_type_or_var = 1;
            if (op == 71 || op == 72) assert(!seen_type_or_var); // Annotations before Types/Vars
            if (op == 32 && n == 4) {
                assert(w[i + 1] < bound);
                ptr_sc[w[i + 1]] = w[i + 2];
                ptr_pt[w[i + 1]] = w[i + 3];
            } else if (op == 71 && n >= 3 && w[i + 1] < bound && w[i + 2] == 24u) {
                nonwritable[w[i + 1]] = 1;
            } else if (op >= 41 && op <= 52 && n >= 3 && w[i + 2] < bound) {
                is_const[w[i + 2]] = 1;
            } else if (op == 59 && n >= 4 && w[i + 2] < bound) {
                var_sc[w[i + 2]] = w[i + 3];
                assert(ptr_sc[w[i + 1]] == w[i + 3]);
                ptr_root_sc[w[i + 2]] = w[i + 3];
                if (w[i + 3] == 12u) {
                    assert(nonwritable[w[i + 2]]);
                    ssbo_vars++;
                } else if (w[i + 3] == 2u) {
                    ubo_vars++;
                }
            }
        } else {
            if ((op == 65 || op == 66) && n >= 4 && w[i + 2] < bound && w[i + 3] < bound) {
                uint32_t rsc = ptr_root_sc[w[i + 3]];
                if (rsc == 12u || rsc == 2u) {
                    assert(ptr_sc[w[i + 1]] == rsc);
                    ptr_root_sc[w[i + 2]] = rsc;
                    if (rsc == 2u) {
                        for (uint32_t k = 4; k < n; k++) assert(w[i + k] < bound && is_const[w[i + k]]);
                    }
                }
            }
        }
        i += n;
    }
    assert(fn > 5);
    assert(ssbo_vars == expect_ssbo_vars);
    assert(ubo_vars == expect_ubo_vars);
    free(ptr_sc); free(ptr_pt); free(nonwritable); free(is_const); free(var_sc); free(ptr_root_sc);
}

int main(int argc, char **argv) {
    // 1. Synthetic module: two Uniform vars sharing struct %6; %12 has dynamic array index, %13 has static only.
    uint32_t raw[] = {
        0x07230203u, 0x10300u, 0u, 26u, 0u,
        4u<<16|71u, 12u, 33u, 1u,                // OpDecorate %12 Binding 1
        4u<<16|71u, 13u, 33u, 2u,                // OpDecorate %13 Binding 2
        3u<<16|22u, 1u, 32u,                     // %1 = f32
        4u<<16|23u, 2u, 1u, 4u,                  // %2 = vec4<f32>
        4u<<16|21u, 3u, 32u, 1u,                 // %3 = i32
        4u<<16|43u, 3u, 4u, 4u,                  // %4 = 4
        4u<<16|28u, 5u, 2u, 4u,                  // %5 = vec4[4]
        3u<<16|30u, 6u, 5u,                      // %6 = struct { vec4[4] }
        4u<<16|32u, 7u, 2u, 6u,                  // %7 = ptr Uniform %6
        4u<<16|32u, 8u, 2u, 2u,                  // %8 = ptr Uniform %2
        4u<<16|43u, 3u, 9u, 0u,                  // %9 = 0
        2u<<16|19u, 11u,                         // %11 = void
        3u<<16|33u, 10u, 11u,                    // %10 = fn_type(void)
        4u<<16|32u, 21u, 1u, 3u,                 // %21 = ptr Input i32
        4u<<16|59u, 7u, 12u, 2u,                 // %12 = Uniform var (binding 1, dynamic)
        4u<<16|59u, 7u, 13u, 2u,                 // %13 = Uniform var (binding 2, static)
        4u<<16|59u, 21u, 14u, 1u,                // %14 = Input var
        5u<<16|54u, 11u, 15u, 0u, 10u,           // OpFunction
        2u<<16|248u, 16u,                        // OpLabel
        4u<<16|61u, 3u, 17u, 14u,                // %17 = i32 (dynamic index)
        6u<<16|65u, 8u, 18u, 12u, 9u, 17u,       // OpAccessChain %8 %18 %12 0 %17
        4u<<16|61u, 2u, 19u, 18u,                // OpLoad %2 %19 %18
        6u<<16|65u, 8u, 22u, 13u, 9u, 9u,        // OpAccessChain %8 %22 %13 0 0
        4u<<16|61u, 2u, 23u, 22u,                // OpLoad %2 %23 %22
        1u<<16|253u,                             // OpReturn
        1u<<16|56u                               // OpFunctionEnd
    };
    dmsv_bind binds[2] = {
        { .kind = RK_CBUF, .desc = RD_UBO, .binding = 1, .count = 1 },
        { .kind = RK_CBUF, .desc = RD_UBO, .binding = 2, .count = 1 },
    };
    vkshader_t sh = { .nbind = 2, .b = binds, .ubo_as_ssbo = 0 };
    uint32_t nw = sizeof(raw) / 4;
    uint32_t *w = malloc(sizeof(raw)); memcpy(w, raw, sizeof(raw));
    w = spv_mali_ubo_to_ssbo(&sh, w, &nw, 1, 1);
    assert(sh.ubo_as_ssbo == 1ull);
    verify_spv_ssbo(w, nw, 1, 1);
    free(w);

    // 2. Real SPIR-V file(s) passed via argv (optional): <in.spv> <out.spv>
    for (int a = 1; a + 1 < argc; a += 2) {
        FILE *f = fopen(argv[a], "rb");
        assert(f);
        fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
        assert(sz > 20 && (sz % 4) == 0);
        uint32_t rnw = (uint32_t)(sz / 4);
        uint32_t *rw = malloc((size_t)sz);
        assert(fread(rw, 1, (size_t)sz, f) == (size_t)sz);
        fclose(f);
        dmsv_bind rbinds[8] = {0};
        for (int bi = 0; bi < 8; bi++) {
            rbinds[bi].kind = RK_CBUF; rbinds[bi].desc = RD_UBO;
            rbinds[bi].binding = (uint16_t)bi; rbinds[bi].count = 1;
        }
        vkshader_t rsh = { .nbind = 8, .b = rbinds, .ubo_as_ssbo = 0 };
        rw = spv_mali_ubo_dyn_comp(rw, &rnw, (uint64_t)a);
        rw = spv_mali_ubo_to_ssbo(&rsh, rw, &rnw, (uint64_t)a, 1);
        assert(rsh.ubo_as_ssbo != 0);
        FILE *of = fopen(argv[a + 1], "wb");
        assert(of);
        assert(fwrite(rw, 4, rnw, of) == rnw);
        fclose(of);
        // Re-run with init_meta=0 (variant path) and confirm identical promotion
        uint32_t rnw2 = (uint32_t)(sz / 4);
        FILE *f2 = fopen(argv[a], "rb");
        uint32_t *rw2 = malloc((size_t)sz);
        assert(fread(rw2, 1, (size_t)sz, f2) == (size_t)sz);
        fclose(f2);
        rw2 = spv_mali_ubo_dyn_comp(rw2, &rnw2, (uint64_t)a);
        rw2 = spv_mali_ubo_to_ssbo(&rsh, rw2, &rnw2, (uint64_t)a, 0);
        assert(rnw2 == rnw && memcmp(rw, rw2, (size_t)rnw * 4) == 0);
        free(rw); free(rw2);
    }
    return 0;
}
'''


class MaliUboToSsboTest(unittest.TestCase):
    def test_rewrite_and_verify(self):
        cc = shutil.which("clang") or shutil.which("gcc")
        self.assertIsNotNone(cc, "Need clang or gcc to run SPIR-V rewrite harness")
        src = SHADER_C.read_text()
        funcs = extract_fn(src, "static uint32_t *spv_mali_ubo_dyn_comp(") + "\n" + \
                extract_fn(src, "static int mali_ubo_ssbo_on(") + "\n" + \
                extract_fn(src, "static uint32_t *spv_mali_ubo_to_ssbo(")
        with tempfile.TemporaryDirectory() as td:
            c_path = Path(td) / "harness.c"
            exe_path = Path(td) / "harness"
            c_path.write_text(HARNESS.replace("__FUNCS__", funcs))
            subprocess.run([cc, "-O2", "-Wall", "-Wextra", str(c_path), "-o", str(exe_path)], check=True)
            subprocess.run([str(exe_path)], check=True)

            sonic_dmsv = ROOT / ".work" / "xbox-controls-build" / "inputs" / "sonic.dmsv"
            shadow_dmsv = ROOT / ".work" / "xbox-controls-build" / "inputs" / "shadow.dmsv"
            if sonic_dmsv.is_file() and shadow_dmsv.is_file():
                import sys
                sys.path.insert(0, str(ROOT / "nxnative" / "dm" / "android" / "tools"))
                import dmsv
                cases = [
                    (sonic_dmsv, ("36a25f14f6f9e7d1", "187343a39afdd569", "419dbf2feaa6a1b1", "ac7d9e34b9e31fb6")),
                    (shadow_dmsv, ("b20e095ec78448cc", "621efcf9b9872f7c")),
                ]
                spv_args = []
                outs = []
                for path, keys in cases:
                    want = {int(k, 16): k for k in keys}
                    with dmsv.Bundle(str(path)) as b:
                        for e in b.entries:
                            if e[0] in want:
                                kh = want[e[0]]
                                p_in = Path(td) / f"{kh}.in.spv"
                                p_out = Path(td) / f"{kh}.out.spv"
                                p_in.write_bytes(b.spv(e))
                                spv_args.extend([str(p_in), str(p_out)])
                                outs.append(p_out)
                self.assertEqual(len(outs), 6)
                subprocess.run([str(exe_path), *spv_args], check=True)
                sval = shutil.which("spirv-val")
                if sval:
                    for p_out in outs:
                        subprocess.run([sval, "--target-env", "vulkan1.1", str(p_out)], check=True)


if __name__ == "__main__":
    unittest.main()
