"""Check unused interlock removal without requiring a Vulkan device."""
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path


class Interlock(unittest.TestCase):
    @unittest.skipUnless(shutil.which("cc"), "requires a C compiler")
    def test_prefix_and_live_interlock(self):
        src = (Path(__file__).resolve().parents[1] /
               "nxnative/dm/android/gfx_vk_shader.c").read_text()
        start = src.index("    int clip_builtin")
        end = src.index("    if (init_meta) { s->xfb", start)
        strip = src.index("    if (!interlock_used)", end)
        after = src.index("    static int one_lane", strip)
        code = r"""
#include <assert.h>
#include <stdint.h>
#include <string.h>
static unsigned patch(uint32_t *w, uint32_t nw) {
    struct { int set; unsigned xfb_stride[4]; } obj = {0}, *s = &obj;
    int init_meta = 0, stage = 1;
""" + src[start:end] + src[strip:after] + r"""
    return nw;
}
int main(void) {
    uint32_t mod[] = {0x07230203,0x10300,0,10,0,
        2u<<16|17,1, 2u<<16|17,5378, 2u<<16|17,50,
        10u<<16|10,0,0,0,0,0,0,0,0,0,
        3u<<16|14,0,1, 1u<<16|5364,1u<<16|5365};
    memcpy(mod+12,"SPV_EXT_fragment_shader_interlock",34);
    uint32_t copy[sizeof(mod)/4];
    memcpy(copy,mod,sizeof mod);
    assert(patch(copy,26)==26 && !memcmp(copy,mod,sizeof mod));
    assert(patch(copy,24)==12);
    assert(!memcmp(copy,mod,7*4));
    assert(!memcmp(copy+7,mod+9,2*4));
    assert(!memcmp(copy+9,mod+21,3*4));
    assert(patch(copy,12)==12);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "check"
            subprocess.run(["cc", "-std=c11", "-x", "c", "-", "-o", exe],
                           input=code, text=True, check=True)
            subprocess.run([exe], check=True)
