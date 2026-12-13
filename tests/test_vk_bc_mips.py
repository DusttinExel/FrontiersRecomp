"""Check all subranges of full and reduced BC mip chains."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


class BCMips(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'requires a C compiler')
    def test_partial_views(self):
        src = (Path(__file__).resolve().parents[1] /
               'nxnative/dm/android/gfx_vk_tex.c').read_text()
        start = src.index('    uint32_t lv0 = vw && vw->set_levels')
        body = src[start:src.index('    // a 3D image', start)]
        code = r"""
#include <stdint.h>
#include <assert.h>
int main(void) {
    for (unsigned reduced=0; reduced<=1; reduced++)
    for (unsigned n=1; n<=16; n++)
    for (unsigned first=0; first<n; first++)
    for (unsigned count=0; count<=n-first; count++) {
        struct { unsigned bc_half,orig_levels,levels; } image={reduced,n,n-(reduced && n>1)}, *im=&image;
        struct { unsigned set_levels,base_level,nlevels; } view={1,first,count}, *vw=&view;
""" + body + r"""
        unsigned last=count ? first+count-1 : n-1;
        assert(lv0==first-(reduced && first>0));
        assert(lv0+nlv-1==last-(reduced && last>0));
        assert(nlv && lv0+nlv<=im->levels);
    }
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'mips'
            subprocess.run(['cc','-std=c11','-x','c','-','-o',exe],
                           input=code,text=True,check=True)
            subprocess.run([exe],check=True)
