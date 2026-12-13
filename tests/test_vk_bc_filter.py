"""Numerical checks of the CPU texture filter on devices without BC."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class BCFilter(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'requires a C compiler')
    def test_hdr_rounding_and_srgb(self):
        src = (Path(__file__).resolve().parents[1] /
               'nxnative/dm/android/gfx_vk_tex.c').read_text()
        body = src[src.index('static inline float bc_h2f'):src.index('static int bc_cpu_half_on')]
        code = r"""
#include <stdint.h>
#include <stdlib.h>
#include <math.h>
#include <assert.h>
#include <string.h>
#include <pthread.h>
enum { VK_FORMAT_R8G8B8A8_SRGB = 43 };
typedef struct { int dbpp, vk; } vkfmt_t;
""" + body + r"""
static double linear(double x) {
    x /= 255;
    return x <= 0.04045 ? x/12.92 : pow((x+0.055)/1.055, 2.4);
}
int main(void) {
    for (unsigned i=0; i<0x7bff; i++) {
        float mid = (bc_h2f(i) + bc_h2f(i+1))*0.5f;
        unsigned even = i + (i&1);
        assert(bc_f2h(mid)==even && bc_f2h(-mid)==(even|0x8000));
    }
    vkfmt_t f = {8,0};
    uint16_t hdr[16] = {0}, out[4];
    for (int i=0;i<4;i++) hdr[i*4] = i ? 0x4000 : 0x3fff;
    vk_bc_downsample_2x(&f,(uint8_t*)hdr,2,2,(uint8_t*)out);
    assert(out[0]==0x4000);
    f.dbpp=4;
    for (int i=0;i<256;i++) for (int j=0;j<256;j++) {
        uint8_t rgba[16], dst[4];
        memset(rgba,i,8); memset(rgba+8,j,8);
        f.vk=VK_FORMAT_R8G8B8A8_SRGB;
        vk_bc_downsample_2x(&f,rgba,2,2,dst);
        double x = (linear(i)+linear(j))/2;
        int ref = lround(255*(x<=0.0031308 ? 12.92*x : 1.055*pow(x,1/2.4)-0.055));
        assert(abs(dst[0]-ref)<=1 && dst[0]==dst[1] && dst[0]==dst[2]);
        assert(dst[3]==(i+j+1)/2);
        if (i==0 && j==255) assert(dst[0]==188);
        f.vk=0;
        vk_bc_downsample_2x(&f,rgba,2,2,dst);
        for (int k=0;k<4;k++) assert(dst[k]==(i+j+1)/2);
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'filter'
            subprocess.run(['cc','-O2','-std=c11','-x','c','-','-o',exe,'-lm','-pthread'],
                           input=code,text=True,check=True)
            subprocess.run([exe],check=True)
