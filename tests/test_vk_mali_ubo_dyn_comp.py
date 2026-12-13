"""Exercise spv_mali_ubo_dyn_comp on synthetic and real SXSG SPIR-V modules."""
import os, re, shutil, subprocess, tempfile, unittest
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

enum { VQ_MALI_UBO_DYN_COMP = 0 };
static int g_quirk = 1;
static int vk_quirk(int q) { (void)q; return g_quirk; }
#define VKLOG(...) ((void)0)

__FUNC__

static void verify_spv(const uint32_t *w, uint32_t nw, uint32_t expect_dyn_comp_ac) {
    assert(nw >= 5 && w[0] == 0x07230203u && w[3] > 0);
    uint32_t bound = w[3], fn = 0;
    uint8_t *is_const = calloc(bound, 1);
    uint8_t *is_ubovar = calloc(bound, 1);
    uint8_t *def = calloc(bound, 1);
    uint32_t *ty_pos = calloc(bound, sizeof *ty_pos);
    uint32_t *id_ty = calloc(bound, sizeof *id_ty);
    for (uint32_t i = 5; i < nw;) {
        uint32_t n = w[i] >> 16, op = w[i] & 0xffffu;
        assert(n >= 1 && i + n <= nw);
        if (op == 54) { if (!fn) fn = i; }
        else if (!fn) {
            if (op >= 19 && op <= 39 && n >= 2) { assert(w[i + 1] < bound); ty_pos[w[i + 1]] = i; def[w[i + 1]] = 1; }
            else if (op == 43 && n >= 3) { assert(w[i + 2] < bound); is_const[w[i + 2]] = 1; id_ty[w[i + 2]] = w[i + 1]; def[w[i + 2]] = 1; }
            else if (op == 59 && n >= 4) { assert(w[i + 2] < bound); id_ty[w[i + 2]] = w[i + 1]; if (w[i + 3] == 2u) is_ubovar[w[i + 2]] = 1; def[w[i + 2]] = 1; }
        } else {
            if (n >= 3 && op != 62 && op != 71 && op != 72 && op != 73 && op != 245 && op != 246 && op != 247 &&
                op != 248 && op != 249 && op != 250 && op != 251 && op != 252 && op != 253 && op != 254 && op != 56 && op != 55 &&
                w[i + 1] < bound && ty_pos[w[i + 1]] && w[i + 2] < bound) {
                def[w[i + 2]] = 1;
            }
        }
        i += n;
    }
    uint32_t dyn_comp_ac = 0;
    for (uint32_t i = fn; i < nw;) {
        uint32_t n = w[i] >> 16, op = w[i] & 0xffffu;
        if ((op == 65 || op == 66) && n >= 6 && w[i + 3] < bound && is_ubovar[w[i + 3]]) {
            uint32_t rp = ty_pos[w[i + 1]];
            if (rp && (w[rp] & 0xffffu) == 32 && w[rp + 2] == 2u) {
                uint32_t sp = ty_pos[w[rp + 3]];
                if (sp && ((w[sp] & 0xffffu) == 21 || (w[sp] & 0xffffu) == 22) && w[i + n - 1] < bound && !is_const[w[i + n - 1]]) {
                    dyn_comp_ac++;
                }
            }
        }
        i += n;
    }
    assert(dyn_comp_ac == expect_dyn_comp_ac);
    free(is_const); free(is_ubovar); free(def); free(ty_pos); free(id_ty);
}

int main(int argc, char **argv) {
    // 1. Synthetic module: Uniform struct { vec4[4] } indexed by non-const i32 %comp -> rewritten.
    uint32_t raw[] = {
        0x07230203u, 0x10300u, 0u, 20u, 0u,
        3u<<16|22u, 1u, 32u,                     // %1 = f32
        4u<<16|23u, 2u, 1u, 4u,                  // %2 = vec4<f32>
        4u<<16|21u, 3u, 32u, 1u,                 // %3 = i32
        4u<<16|43u, 3u, 4u, 4u,                  // %4 = 4
        4u<<16|28u, 5u, 2u, 4u,                  // %5 = vec4[4]
        3u<<16|30u, 6u, 5u,                      // %6 = struct { vec4[4] }
        4u<<16|32u, 7u, 2u, 6u,                  // %7 = ptr Uniform %6
        4u<<16|32u, 8u, 2u, 1u,                  // %8 = ptr Uniform %1
        4u<<16|43u, 3u, 9u, 0u,                  // %9 = 0
        3u<<16|33u, 10u, 11u,                    // %10 = fn_type(void) (dummy 11)
        4u<<16|59u, 7u, 12u, 2u,                 // %12 = Uniform var
        4u<<16|59u, 13u, 14u, 1u,                // %14 = Input var (dummy)
        5u<<16|54u, 11u, 15u, 0u, 10u,           // OpFunction
        2u<<16|248u, 16u,                        // OpLabel
        4u<<16|61u, 3u, 17u, 14u,                // %17 = i32 (non-const comp)
        7u<<16|65u, 8u, 18u, 12u, 9u, 9u, 17u,   // OpAccessChain %8 %18 %12 0 0 %17
        4u<<16|61u, 1u, 19u, 18u,                // OpLoad %1 %19 %18
        1u<<16|253u,                             // OpReturn
        1u<<16|56u                               // OpFunctionEnd
    };
    uint32_t nw = sizeof(raw) / 4;
    uint32_t *w = malloc(sizeof(raw)); memcpy(w, raw, sizeof(raw));
    g_quirk = 0;
    uint32_t *unchanged = spv_mali_ubo_dyn_comp(w, &nw, 1);
    assert(unchanged == w && nw == sizeof(raw) / 4);
    g_quirk = 1;
    w = spv_mali_ubo_dyn_comp(w, &nw, 1);
    assert(nw > sizeof(raw) / 4);
    verify_spv(w, nw, 0);
    free(w);

    // 2. Real SPIR-V file(s) passed via argv
    for (int a = 1; a < argc; a++) {
        FILE *f = fopen(argv[a], "rb");
        assert(f);
        fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
        assert(sz > 20 && (sz % 4) == 0);
        uint32_t *rw = malloc((size_t)sz); assert(rw);
        assert(fread(rw, 1, (size_t)sz, f) == (size_t)sz);
        fclose(f);
        uint32_t rnw = (uint32_t)(sz / 4);
        rw = spv_mali_ubo_dyn_comp(rw, &rnw, 0);
        verify_spv(rw, rnw, 0);
        free(rw);
    }
    return 0;
}
'''


class MaliUboDynCompTests(unittest.TestCase):
    def test_rewrite_synthetic_and_real_sxsg(self):
        cc = shutil.which("cc") or shutil.which("clang") or shutil.which("gcc")
        if not cc:
            self.skipTest("no host C compiler")
        fn = extract_fn(SHADER_C.read_text(encoding="utf-8"), "static uint32_t *spv_mali_ubo_dyn_comp(")
        code = HARNESS.replace("__FUNC__", fn)
        args = []
        import struct
        for dmsv_rel, key in (
            (".work/xbox-controls-build/inputs/shadow.dmsv", 0xB20E095EC78448CC),
            (".work/xbox-controls-build/inputs/sonic.dmsv", 0x00D760BAB70E57D7),
        ):
            dmsv = ROOT / dmsv_rel
            if not dmsv.exists():
                continue
            data = dmsv.read_bytes()
            _, count = struct.unpack_from("<II", data, 4)
            for i in range(count):
                k, _, soff, slen, _, _, ssize = struct.unpack_from("<QIIIIII", data, 12 + i * 32)
                if k == key:
                    raw = data[soff : soff + slen]
                    if ssize:
                        raw = subprocess.run(["zstd", "-d", "-c"], input=raw, capture_output=True, check=True).stdout
                    args.append((f"{key:016x}.spv", raw))
                    break

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            src = tdir / "t.c"
            exe = tdir / "t"
            src.write_text(code, encoding="utf-8")
            subprocess.run([cc, "-std=c11", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Wno-unused-but-set-variable", "-Werror", str(src), "-o", str(exe)], check=True)
            spv_paths = []
            for name, blob in args:
                p = tdir / name
                p.write_bytes(blob)
                spv_paths.append(str(p))
            subprocess.run([str(exe), *spv_paths], check=True)


if __name__ == "__main__":
    unittest.main()
