"""Exercise spv_vs_depth_neg1([-1, 1] -> [0, 1] clip-depth fallback) against spirv-val."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def extract_spv_vs_depth_neg1():
    csrc = (ROOT / "nxnative/dm/android/gfx_vk_shader.c").read_text(encoding="utf-8")
    i0 = csrc.index("static uint32_t *spv_vs_depth_neg1(")
    i1 = csrc.index("\nstatic VkShaderModule vk_shader_module_(", i0)
    return csrc[i0:i1]


HARNESS = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
""" + extract_spv_vs_depth_neg1() + r"""
int main(int argc, char **argv) {
    if (argc == 3) {
        FILE *f = fopen(argv[1], "rb");
        assert(f);
        fseek(f, 0, SEEK_END);
        long sz = ftell(f);
        fseek(f, 0, SEEK_SET);
        uint32_t *w = malloc((size_t)sz);
        assert(w && fread(w, 1, (size_t)sz, f) == (size_t)sz);
        fclose(f);
        uint32_t nw = 0;
        uint32_t *o = spv_vs_depth_neg1(w, (uint32_t)(sz / 4), &nw);
        assert(o && nw > (uint32_t)(sz / 4));
        FILE *out = fopen(argv[2], "wb");
        assert(out && fwrite(o, 4, nw, out) == nw);
        fclose(out);
        free(o);
        free(w);
        return 0;
    }
    // Minimal vertex shader with gl_PerVertex { vec4 gl_Position; }
    uint32_t w[] = {
        0x07230203u, 0x00010300u, 0, 20, 0,
        2u<<16|17u, 1,                                  // OpCapability Shader
        3u<<16|14u, 0, 1,                               // OpMemoryModel Logical GLSL450
        6u<<16|15u, 0, 10, 0x6e69616du, 0, 5,           // OpEntryPoint Vertex %10 "main" %5
        5u<<16|72u, 4, 0, 11, 0,                        // OpMemberDecorate %4 0 BuiltIn Position
        3u<<16|71u, 4, 2,                               // OpDecorate %4 Block
        2u<<16|19u, 1,                                  // OpTypeVoid (%1)
        3u<<16|33u, 2, 1,                               // OpTypeFunction %2 %1
        3u<<16|22u, 3, 32,                              // OpTypeFloat 32 (%3)
        4u<<16|23u, 6, 3, 4,                            // OpTypeVector %3 4 (%6)
        3u<<16|30u, 4, 6,                               // OpTypeStruct %6 (%4)
        4u<<16|32u, 7, 3, 4,                            // OpTypePointer Output %4 (%7)
        4u<<16|59u, 7, 5, 3,                            // OpVariable %7 Output (%5)
        5u<<16|54u, 1, 10, 0, 2,                        // OpFunction %1 %10 None %2
        2u<<16|248u, 11,                                // OpLabel %11
        1u<<16|253u,                                    // OpReturn
        1u<<16|56u                                      // OpFunctionEnd
    };
    uint32_t nw = 0;
    uint32_t *o = spv_vs_depth_neg1(w, sizeof(w) / 4, &nw);
    assert(o && nw > sizeof(w) / 4);
    int seen_fadd = 0, seen_fmul = 0, seen_store = 0;
    for (uint32_t i = 5; i < nw; i += o[i] >> 16) {
        uint32_t op = o[i] & 0xffffu;
        if (op == 129u) seen_fadd++;
        if (op == 133u) seen_fmul++;
        if (op == 62u) seen_store++;
    }
    assert(seen_fadd == 1 && seen_fmul == 1 && seen_store == 1);
    FILE *out = fopen(argv[1], "wb");
    assert(out && fwrite(o, 4, nw, out) == nw);
    fclose(out);
    free(o);
    return 0;
}
"""


class VsDepthNeg1Test(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "a host C compiler is required")
    def test_synthetic_and_sonic_vs_depth_neg1(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / "test.c").write_text(HARNESS, encoding="utf-8")
            subprocess.run(["cc", "-std=c11", "-Wall", "-Wextra", "-Werror", str(p / "test.c"), "-o", str(p / "test")], check=True)
            syn_out = p / "syn.spv"
            subprocess.run([str(p / "test"), str(syn_out)], check=True)
            if shutil.which("spirv-val"):
                subprocess.run(["spirv-val", "--target-env", "vulkan1.1", str(syn_out)], check=True)

            sonic_bundle = ROOT / ".work/final-artifacts/sonic_opt_vs.dmsv"
            if sonic_bundle.exists():
                sys.path.insert(0, str(ROOT / "nxnative/dm/android/tools"))
                import dmsv
                with dmsv.Bundle(str(sonic_bundle)) as b:
                    spv = next((b.spv(e) for e in b.entries if e[0] == 0x36a25f14f6f9e7d1), None)
                self.assertIsNotNone(spv)
                in_spv = p / "sonic_in.spv"
                out_spv = p / "sonic_out.spv"
                in_spv.write_bytes(spv)
                subprocess.run([str(p / "test"), str(in_spv), str(out_spv)], check=True)
                if shutil.which("spirv-val"):
                    subprocess.run(["spirv-val", "--target-env", "vulkan1.1", str(out_spv)], check=True)
