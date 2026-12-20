"""Verify Visuals 4th menu tab, per-effect loader overrides, and RomFS mods_init."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class SxsgVisualsAndModsTest(unittest.TestCase):
    def test_menu_tabs_and_visual_items(self):
        h = (ROOT / "nxnative/dm/android/overlay_layout.h").read_text()
        self.assertIn("#define OVM_TABS 4", h)
        self.assertIn('"Visuals"', h)
        for sym in ("OVM_MODS", "OVM_V_SHADOWS", "OVM_V_BLOOM", "OVM_V_SSAO", "OVM_V_REFL", "OVM_V_LIGHTS", "OVM_V_FOG", "OVM_V_TEX", "OVM_V_ANISO", "OVM_V_FP16", "OVM_V_CASC", "OVM_V_SHARP", "OVM_V_RESET"):
            self.assertIn(sym, h)

        ldr = (ROOT / "nxnative/dm/host/loader.c").read_text()
        for env_name in ("DM_SXS_SHADOWS", "DM_SXS_BLOOM", "DM_SXS_SSAO", "DM_SXS_REFL", "DM_SXS_CASCADES", "DM_SXS_SSR", "DM_SXS_PLANAR", "DM_SXS_GODRAYS", "DM_SXS_LIGHT_SHAD", "DM_SXS_LIGHTS", "DM_SXS_FOG", "DM_SXS_CLOUDS", "DM_SXS_DECALS", "DM_SXS_OCCL", "DM_SXS_SCATTER"):
            self.assertIn(env_name, ldr)

        tex = (ROOT / "nxnative/dm/android/gfx_vk_tex.c").read_text()
        self.assertIn('getenv("DM_VK_AF")', tex)

        cas = (ROOT / "nxnative/dm/android/shaders/cas.frag").read_text()
        self.assertIn("FSR_MODE == 3", cas)
        self.assertIn("apply_sgsr(", cas)
        pres = (ROOT / "nxnative/dm/android/gfx_vk_present.c").read_text()
        self.assertIn("cas_mid_ensure(", pres)
        self.assertIn("DM_VK_SHARP_OVERRIDE", pres)
        self.assertIn('"FSR 1.0"', pres)
        self.assertIn('"SGSR"', pres)

        java = (ROOT / "nxnative/dm/android/java/org/nx2a/GameActivity.java").read_text()
        self.assertIn("public void openModManager()", java)
        self.assertIn("REQ_PICK_MOD_ZIP", java)
        front = (ROOT / "nxnative/dm/android/front_android.c").read_text()
        self.assertIn("g_sp.mode == 2", front)

    @unittest.skipUnless(shutil.which("cc"), "requires a C compiler")
    def test_mods_init_resolution_and_order(self):
        src = (ROOT / "nxnative/dm/android/front_android.c").read_text()
        body = src[src.index("static int mod_cmp_str"):src.index('__attribute__((visibility("default"))) void ANativeActivity_onCreate')]
        code = r"""
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <dirent.h>
#include <sys/stat.h>
#include <assert.h>
#include <stdatomic.h>
#define LOG(...) do {} while (0)
static _Atomic int g_mods_active_count;
#ifndef __ANDROID__
static size_t strlcpy(char *dst, const char *src, size_t n) {
    size_t l = strlen(src);
    if (n) { size_t c = l < n - 1 ? l : n - 1; memcpy(dst, src, c); dst[c] = 0; }
    return l;
}
#endif
""" + body + r"""
int main(int argc, char **argv) {
    assert(argc == 2);
    unsetenv("DM_ROMFS_OVERLAY");
    mods_init(argv[1]);
    const char *ov = getenv("DM_ROMFS_OVERLAY");
    assert(ov != NULL);
    assert(atomic_load(&g_mods_active_count) == 2);
    char expected[4096];
    snprintf(expected, sizeof expected, "%s/romfs_mods/AlphaMod/romfs:%s/romfs_mods/GammaMod", argv[1], argv[1]);
    assert(strcmp(ov, expected) == 0);
    return 0;
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            tpath = Path(tmp)
            mods = tpath / "romfs_mods"
            (mods / "AlphaMod" / "romfs").mkdir(parents=True)
            (mods / "BetaDisabled" / "romfs").mkdir(parents=True)
            (mods / "GammaMod").mkdir(parents=True)
            (mods / "mods.txt").write_text("AlphaMod=1\nBetaDisabled=0\nGammaMod=1\n")
            exe = tpath / "mods_test"
            subprocess.run(["cc", "-std=c11", "-x", "c", "-", "-o", str(exe)], input=code, text=True, check=True)
            subprocess.run([str(exe), str(tpath)], check=True, timeout=10)
