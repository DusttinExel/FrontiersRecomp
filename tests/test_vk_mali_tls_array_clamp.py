"""Exercise spv_clamp_fn_array_idx on synthetic and real SXSG SPIR-V modules."""
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHADER_C = ROOT / "nxnative" / "dm" / "android" / "gfx_vk_shader.c"
sys.path.insert(0, str(ROOT / "nxnative" / "dm" / "android" / "tools"))
import dmsv  # noqa: E402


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

#define VKLOG(...) ((void)0)

__FUNC__

static int count_op(const uint32_t *w, uint32_t nw, uint32_t opcode) {
    int cnt = 0;
    for (uint32_t i = 5; i < nw;) {
        uint32_t wc = w[i] >> 16, op = w[i] & 0xffffu;
        assert(wc >= 1 && i + wc <= nw);
        if (op == opcode) cnt++;
        i += wc;
    }
    return cnt;
}

static uint32_t *read_spv(const char *path, uint32_t *nw_out) {
    FILE *f = fopen(path, "rb");
    assert(f != NULL);
    fseek(f, 0, SEEK_END);
    long sz = ftell(f);
    fseek(f, 0, SEEK_SET);
    assert(sz >= 20 && (sz & 3) == 0);
    uint32_t *buf = malloc((size_t)sz);
    assert(buf && fread(buf, 1, (size_t)sz, f) == (size_t)sz);
    fclose(f);
    *nw_out = (uint32_t)(sz / 4);
    return buf;
}

static void write_spv(const char *path, const uint32_t *w, uint32_t nw) {
    FILE *f = fopen(path, "wb");
    assert(f && fwrite(w, 4, nw, f) == nw);
    fclose(f);
}

int main(int argc, char **argv) {
    // 1. Synthetic Private (StorageClass 6) array of N=8 (power-of-two) -> OpBitwiseAnd clamp.
    uint32_t syn_priv[] = {
        0x07230203u, 0x10300u, 0u, 15u, 0u,
        2u<<16|19u, 1u,                          // %1 = void
        4u<<16|21u, 2u, 32u, 0u,                 // %2 = u32
        4u<<16|43u, 2u, 3u, 8u,                  // %3 = 8
        4u<<16|28u, 4u, 2u, 3u,                  // %4 = u32[8]
        4u<<16|32u, 5u, 6u, 4u,                  // %5 = ptr Private u32[8]
        4u<<16|32u, 6u, 6u, 2u,                  // %6 = ptr Private u32
        4u<<16|32u, 7u, 1u, 2u,                  // %7 = ptr Input u32
        3u<<16|33u, 8u, 1u,                      // %8 = fn_type(void)
        4u<<16|59u, 5u, 9u, 6u,                  // %9 = Private u32[8]
        4u<<16|59u, 7u, 10u, 1u,                 // %10 = Input u32
        5u<<16|54u, 1u, 11u, 0u, 8u,             // OpFunction
        2u<<16|248u, 12u,                        // OpLabel
        4u<<16|61u, 2u, 13u, 10u,                // %13 = non-const u32
        5u<<16|65u, 6u, 14u, 9u, 13u,            // OpAccessChain %6 %14 %9 %13
        1u<<16|253u,
        1u<<16|56u
    };
    uint32_t nw1 = sizeof(syn_priv) / 4;
    uint32_t *w1 = malloc(sizeof(syn_priv));
    memcpy(w1, syn_priv, sizeof(syn_priv));
    w1 = spv_clamp_fn_array_idx(w1, &nw1, 0x1111ull);
    assert(count_op(w1, nw1, 199u) == 1);
    free(w1);

    // 2. Synthetic Function (StorageClass 7) array of N=5 (non-pow2) -> OpULessThan + OpSelect.
    uint32_t syn_fn[] = {
        0x07230203u, 0x10300u, 0u, 15u, 0u,
        2u<<16|19u, 1u,                          // %1 = void
        4u<<16|21u, 2u, 32u, 1u,                 // %2 = i32
        4u<<16|43u, 2u, 3u, 5u,                  // %3 = 5
        4u<<16|28u, 4u, 2u, 3u,                  // %4 = i32[5]
        4u<<16|32u, 5u, 7u, 4u,                  // %5 = ptr Function i32[5]
        4u<<16|32u, 6u, 7u, 2u,                  // %6 = ptr Function i32
        4u<<16|32u, 7u, 1u, 2u,                  // %7 = ptr Input i32
        3u<<16|33u, 8u, 1u,                      // %8 = fn_type(void)
        4u<<16|59u, 7u, 10u, 1u,                 // %10 = Input i32
        5u<<16|54u, 1u, 11u, 0u, 8u,             // OpFunction
        2u<<16|248u, 12u,                        // OpLabel
        4u<<16|59u, 5u, 9u, 7u,                  // %9 = Function i32[5]
        4u<<16|61u, 2u, 13u, 10u,                // %13 = non-const i32
        5u<<16|65u, 6u, 14u, 9u, 13u,            // OpAccessChain %6 %14 %9 %13
        1u<<16|253u,
        1u<<16|56u
    };
    uint32_t nw2 = sizeof(syn_fn) / 4;
    uint32_t *w2 = malloc(sizeof(syn_fn));
    memcpy(w2, syn_fn, sizeof(syn_fn));
    w2 = spv_clamp_fn_array_idx(w2, &nw2, 0x2222ull);
    assert(count_op(w2, nw2, 176u) == 1);
    assert(count_op(w2, nw2, 169u) == 1);
    free(w2);

    // 3. Process CLI file pairs: <key_hex> <in.spv> <out.spv> <expect_and> <expect_cmp>
    for (int a = 1; a + 4 < argc; a += 5) {
        uint64_t key = strtoull(argv[a], NULL, 16);
        const char *in_p = argv[a + 1];
        const char *out_p = argv[a + 2];
        int expect_and = atoi(argv[a + 3]);
        int expect_cmp = atoi(argv[a + 4]);
        uint32_t nw = 0;
        uint32_t *w = read_spv(in_p, &nw);
        int base_and = count_op(w, nw, 199u);
        int base_cmp = count_op(w, nw, 176u);
        w = spv_clamp_fn_array_idx(w, &nw, key);
        int new_and = count_op(w, nw, 199u);
        int new_cmp = count_op(w, nw, 176u);
        assert((new_and - base_and) == expect_and);
        assert((new_cmp - base_cmp) == expect_cmp);
        write_spv(out_p, w, nw);
        free(w);
    }
    return 0;
}
'''


class MaliTlsArrayClampTest(unittest.TestCase):
    def test_synthetic_and_real_shaders_with_spirv_val(self):
        cc = shutil.which("clang") or shutil.which("cc") or shutil.which("gcc")
        self.assertIsNotNone(cc, "C compiler required")
        spirv_val = shutil.which("spirv-val")
        src = SHADER_C.read_text(encoding="utf-8")
        fn = extract_fn(src, "static uint32_t *spv_clamp_fn_array_idx(")
        code = HARNESS.replace("__FUNC__", fn)

        cases = []
        sonic_dmsv = ROOT / ".work" / "sxsg-sonic-input" / "01005EA01C0FC001_build" / "android" / "shaders.dmsv"
        shadow_dmsv = ROOT / ".work" / "sxsg-input" / "01005EA01C0FC000_build" / "android" / "shaders.dmsv"

        sonic_expect = {
            0xae6b9c6e262d5a7a: (10, 0),
            0x0161d87252894c03: (8, 0),
            0x6f1a624dd0129a11: (8, 0),
            0xde71c5077f3856e1: (0, 0),
        }
        if sonic_dmsv.is_file():
            with dmsv.Bundle(str(sonic_dmsv)) as b:
                for e in b.entries:
                    if e[0] in sonic_expect:
                        ea, ec = sonic_expect[e[0]]
                        cases.append((f"{e[0]:016x}", b.spv(e), ea, ec))

        if shadow_dmsv.is_file():
            # Shadow fragment shader with Private array length 132 (non-power-of-two) and 7 dynamic accesses.
            with dmsv.Bundle(str(shadow_dmsv)) as b:
                for e in b.entries:
                    if e[0] == 0x3e65d5bb47c6a940:
                        cases.append((f"{e[0]:016x}", b.spv(e), 0, 7))
                        break

        with tempfile.TemporaryDirectory() as tmp:
            tdir = Path(tmp)
            c_path = tdir / "clamp_test.c"
            exe_path = tdir / "clamp_test"
            c_path.write_text(code, encoding="utf-8")
            subprocess.run(
                [cc, "-std=c11", "-Wall", "-Wextra", "-Wno-unused-parameter", "-Werror", str(c_path), "-o", str(exe_path)],
                check=True,
            )
            cli = []
            out_paths = []
            raw_by_out = {}
            for key_hex, raw, ea, ec in cases:
                in_p = tdir / f"{key_hex}.in.spv"
                out_p = tdir / f"{key_hex}.out.spv"
                in_p.write_bytes(raw)
                cli += [key_hex, str(in_p), str(out_p), str(ea), str(ec)]
                out_paths.append((key_hex, out_p, ea, ec))
                raw_by_out[out_p] = raw
            subprocess.run([str(exe_path), *cli], check=True)

            for key_hex, out_p, ea, ec in out_paths:
                patched = out_p.read_bytes()
                if ea == 0 and ec == 0:
                    self.assertEqual(patched, raw_by_out[out_p], f"{key_hex} should remain unchanged")
                else:
                    self.assertGreater(len(patched), len(raw_by_out[out_p]))
                if spirv_val:
                    subprocess.run([spirv_val, "--target-env", "vulkan1.1", str(out_p)], check=True)

    @staticmethod
    def _iter_ops(w):
        i = 5
        while i < len(w):
            wc = w[i] >> 16
            if not wc or i + wc > len(w):
                break
            yield i
            i += wc


if __name__ == "__main__":
    unittest.main()
