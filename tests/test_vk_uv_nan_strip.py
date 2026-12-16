"""Exercise spv_strip_uv_nan_guard on synthetic and real SXSG SPIR-V modules."""
import shutil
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


HARNESS = r"""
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
    if (argc >= 3) {
        uint32_t nw = 0;
        uint32_t *w = read_spv(argv[1], &nw);
        int before_isnan = count_op(w, nw, 156u);
        int before_sel = count_op(w, nw, 169u);
        w = spv_strip_uv_nan_guard(w, &nw, 0x1234ull);
        int after_isnan = count_op(w, nw, 156u);
        int after_sel = count_op(w, nw, 169u);
        printf("PATCHED %s: OpIsNan %d->%d OpSelect %d->%d\n",
               argv[1], before_isnan, after_isnan, before_sel, after_sel);
        write_spv(argv[2], w, nw);
        free(w);
    }
    return 0;
}
"""


class UvNanStripTests(unittest.TestCase):
    def setUp(self):
        self.cc = shutil.which("clang") or shutil.which("cc") or shutil.which("gcc")
        if not self.cc:
            self.skipTest("No C compiler available")
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        src = SHADER_C.read_text(encoding="utf-8")
        fn = extract_fn(src, "static uint32_t *spv_strip_uv_nan_guard")
        c_path = Path(self.tmp.name) / "test_uv_nan.c"
        self.exe = Path(self.tmp.name) / "test_uv_nan"
        c_path.write_text(HARNESS.replace("__FUNC__", fn), encoding="utf-8")
        subprocess.run([self.cc, "-O2", "-Wall", "-Werror", str(c_path), "-o", str(self.exe)], check=True)

    def _run_case(self, spv_bytes: bytes, tag: str) -> tuple[bytes, str]:
        inp = Path(self.tmp.name) / f"{tag}_in.spv"
        out = Path(self.tmp.name) / f"{tag}_out.spv"
        inp.write_bytes(spv_bytes)
        r = subprocess.run([str(self.exe), str(inp), str(out)], capture_output=True, text=True, check=True)
        val = shutil.which("spirv-val")
        if val:
            subprocess.run([val, "--target-env", "vulkan1.1", str(out)], check=True)
        return out.read_bytes(), r.stdout.strip()

    def test_synthetic_strip_and_preserve(self):
        asm = shutil.which("spirv-as")
        if not asm:
            self.skipTest("spirv-as not available")
        spv_txt = """
               OpCapability Shader
               OpMemoryModel Logical GLSL450
               OpEntryPoint Fragment %main "main" %uv_in %out_col
               OpExecutionMode %main OriginUpperLeft
               OpDecorate %uv_in Location 0
               OpDecorate %out_col Location 0
               OpDecorate %tex DescriptorSet 0
               OpDecorate %tex Binding 0
       %void = OpTypeVoid
         %fn = OpTypeFunction %void
       %bool = OpTypeBool
      %bvec2 = OpTypeVector %bool 2
        %f32 = OpTypeFloat 32
      %v2f32 = OpTypeVector %f32 2
      %v4f32 = OpTypeVector %f32 4
        %img = OpTypeImage %f32 2D 0 0 0 1 Unknown
       %simg = OpTypeSampledImage %img
    %ptr_in  = OpTypePointer Input %v2f32
   %ptr_simg = OpTypePointer UniformConstant %simg
    %ptr_out = OpTypePointer Output %v4f32
      %uv_in = OpVariable %ptr_in Input
        %tex = OpVariable %ptr_simg UniformConstant
    %out_col = OpVariable %ptr_out Output
       %f0   = OpConstant %f32 0
       %v2z  = OpConstantComposite %v2f32 %f0 %f0
       %v4z  = OpConstantComposite %v4f32 %f0 %f0 %f0 %f0
       %main = OpFunction %void None %fn
      %entry = OpLabel
         %uv = OpLoad %v2f32 %uv_in
       %nan1 = OpIsNan %bvec2 %uv
       %sel1 = OpSelect %v2f32 %nan1 %v2z %uv
        %texv = OpLoad %simg %tex
        %col = OpImageSampleImplicitLod %v4f32 %texv %sel1 None
       %nan2 = OpIsNan %bvec2 %uv
       %sel2 = OpSelect %v2f32 %nan2 %v2z %uv
         %s2 = OpFAdd %v2f32 %sel2 %v2z
        %cx  = OpCompositeExtract %f32 %s2 0
        %res = OpCompositeInsert %v4f32 %cx %col 0
               OpStore %out_col %res
               OpReturn
               OpFunctionEnd
"""
        spv_in = Path(self.tmp.name) / "syn.spv"
        subprocess.run([asm, "--target-env", "vulkan1.1", "-o", str(spv_in)], input=spv_txt, text=True, check=True)
        out_bytes, msg = self._run_case(spv_in.read_bytes(), "syn")
        self.assertIn("OpIsNan 2->1 OpSelect 2->1", msg)
        self.assertLess(len(out_bytes), spv_in.stat().st_size)

    def test_real_sxsg_bundles(self):
        bundles = [
            (ROOT / ".work" / "final-artifacts" / "shadow_v100_v110_opt_all_v2.dmsv",
             {0x169b59836826d5c5, 0xe94994a8ba11b140, 0xb8615fe92535c6fa, 0x1298a8f24424cdca, 0xc8c7265b40504bcb}),
            (ROOT / ".work" / "final-artifacts" / "sonic_opt_all.dmsv",
             {0x8756f04d37e361d3, 0xe1a04adf721037be, 0x8ce0601af9b73527}),
        ]
        found = 0
        for path, keys in bundles:
            if not path.exists():
                continue
            with dmsv.Bundle(str(path)) as b:
                for e in b.entries:
                    if e[0] in keys:
                        found += 1
                        _, msg = self._run_case(bytes(b.spv(e)), f"{e[0]:016x}")
                        print(msg)
        if found == 0:
            self.skipTest("No real .dmsv artifacts found")
        self.assertEqual(found, 8)


if __name__ == "__main__":
    unittest.main()
