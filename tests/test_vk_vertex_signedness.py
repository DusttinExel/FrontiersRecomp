"""Exercise the actual SPIR-V input rewrite, including component pointer types."""
import shutil, subprocess, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = r'''
#include <assert.h>
#include <stdlib.h>
static int fail_at = -1, allocations;
static void *test_malloc(size_t size) { return allocations++ == fail_at ? NULL : malloc(size); }
static void *test_calloc(size_t count, size_t size) { return allocations++ == fail_at ? NULL : calloc(count, size); }
#define malloc test_malloc
#define calloc test_calloc
#include "vk_spv_vertex.h"
#undef malloc
#undef calloc
int main(void) {
    uint32_t w[] = {
        0x07230203,0x10000,0,32,0,
        4u<<16|71,5,30,1,
        4u<<16|21,1,32,1,
        4u<<16|23,2,1,4,
        4u<<16|32,3,1,2,
        4u<<16|32,4,1,1,
        4u<<16|59,3,5,1,
        5u<<16|54,1,10,0,1,
        4u<<16|61,2,12,5,
        5u<<16|65,4,13,5,0,
        4u<<16|61,1,14,13,
        1u<<16|56
    };
    for (uint32_t sign=0; sign<2; sign++) {
        w[12]=sign;
        uint32_t nw=0, *o=spv_vertex_signedness(w,sizeof(w)/4,2,&nw);
        assert(o && nw>sizeof(w)/4 && o[3]>32);
        spv_vtype types[128]={0}; uint32_t var=0, component=0, casts=0, loads=0;
        for (uint32_t i=5;i<nw;) {
            uint32_t n=o[i]>>16, op=o[i]&65535; assert(n && i+n<=nw);
            if (op==21 || op==23 || op==32) types[o[i+1]]=(spv_vtype){op,o[i+2],o[i+3]};
            if (op==59 && o[i+2]==5) var=o[i+1];
            if (op==65) component=o[i+1];
            if (op==61) { loads++; assert(o[i+2]!=12 && o[i+2]!=14); }
            if (op==124) { casts++; assert((o[i+1]==2 && o[i+2]==12) || (o[i+1]==1 && o[i+2]==14)); }
            i+=n;
        }
        assert(casts==2 && loads==2 && var && component);
        uint32_t vector=types[var].b, scalar=types[vector].a;
        assert(types[vector].op==23 && types[scalar].op==21 && types[scalar].a==32 && types[scalar].b==(sign^1));
        assert(types[component].op==32 && types[component].b==scalar);
        free(o);
    }
    // Fetch float for an integer register, then exercise both integer fetch types.
    uint32_t nf=0, *f=spv_vertex_signedness(w,sizeof(w)/4,UINT64_C(2)<<48,&nf);
    assert(f);
    for (unsigned plane=1; plane<=2; plane++) {
        uint32_t nr=0, *r=spv_vertex_signedness(f,nf,UINT64_C(2)<<(16*plane),&nr);
        assert(r);
        spv_vtype ty[128]={0};
        unsigned checked=0;
        for (uint32_t i=5;i<nr;i+=r[i]>>16) {
            unsigned op=r[i]&65535;
            if (op==21 || op==23 || op==32) ty[r[i+1]]=(spv_vtype){op,r[i+2],r[i+3]};
            if (op==59 && r[i+2]==5) {
                spv_vtype scalar=ty[ty[ty[r[i+1]].b].a];
                assert(scalar.op==21 && scalar.b==plane-1);
                checked++;
            }
        }
        assert(checked==1);
        free(r);
    }
    free(f);
    uint32_t n=0; assert(!spv_vertex_signedness(w,sizeof(w)/4,0,&n));
    for (fail_at=0; fail_at<4; fail_at++) {
        allocations=0; n=0;
        assert(!spv_vertex_signedness(w,sizeof(w)/4,2,&n));
    }
    return 0;
}
'''

BITCAST_FOLD_SOURCE = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include "vk_spv_vertex.h"
int main(int argc, char **argv) {
    // Location 10 declared as v4float (id 3), component load (id 14, float) followed by
    // OpBitcast %uint (id 15) and OpBitcast %int (id 16).
    uint32_t w[] = {
        0x07230203, 0x00010300, 0, 20, 0,
        2u<<16|17, 1,                               // OpCapability Shader
        3u<<16|14, 0, 1,                            // OpMemoryModel Logical GLSL450
        6u<<16|15, 0, 10, 0x6e69616d, 0, 5,         // OpEntryPoint Vertex %10 "main" %5
        4u<<16|71, 5, 30, 10,                       // OpDecorate %5 Location 10
        2u<<16|19, 1,                               // OpTypeVoid
        3u<<16|33, 2, 1,                            // OpTypeFunction %2 %1
        3u<<16|22, 3, 32,                           // OpTypeFloat 32 (%3)
        4u<<16|23, 4, 3, 4,                         // OpTypeVector %3 4 (%4)
        4u<<16|32, 6, 1, 4,                         // OpTypePointer Input %4 (%6)
        4u<<16|32, 7, 1, 3,                         // OpTypePointer Input %3 (%7)
        4u<<16|21, 8, 32, 0,                        // OpTypeInt 32 0 (%8 = uint)
        4u<<16|21, 9, 32, 1,                        // OpTypeInt 32 1 (%9 = int)
        4u<<16|43, 9, 11, 0,                        // OpConstant %9 0 (%11)
        4u<<16|59, 6, 5, 1,                         // OpVariable %6 Input (%5)
        5u<<16|54, 1, 10, 0, 2,                     // OpFunction %1 %10 None %2
        2u<<16|248, 12,                             // OpLabel %12
        5u<<16|65, 7, 13, 5, 11,                    // OpAccessChain %7 %13 %5 %11
        4u<<16|61, 3, 14, 13,                       // OpLoad %3 %14 %13
        4u<<16|124, 8, 15, 14,                      // OpBitcast %8 %15 %14
        4u<<16|124, 9, 16, 14,                      // OpBitcast %9 %16 %14
        1u<<16|253,                                 // OpReturn
        1u<<16|56                                   // OpFunctionEnd
    };
    uint32_t nw = 0;
    uint32_t *o = spv_vertex_signedness(w, sizeof(w)/4, UINT64_C(1) << (16*1 + 10), &nw);
    assert(o && nw > sizeof(w)/4);
    uint32_t uint_load = 0, seen_copy = 0, seen_int_cast = 0;
    for (uint32_t i = 5; i < nw; i += o[i] >> 16) {
        uint32_t op = o[i] & 0xffff;
        if (op == 61 && o[i+1] == 8) uint_load = o[i+2];
        if (op == 83 && o[i+1] == 8 && o[i+2] == 15) {
            assert(uint_load && o[i+3] == uint_load);
            seen_copy++;
        }
        if (op == 124 && o[i+1] == 9 && o[i+2] == 16) {
            assert(uint_load && o[i+3] == uint_load);
            seen_int_cast++;
        }
    }
    assert(seen_copy == 1 && seen_int_cast == 1);
    if (argc > 1) {
        FILE *fp = fopen(argv[1], "wb");
        assert(fp);
        assert(fwrite(o, 4, nw, fp) == nw);
        fclose(fp);
    }
    free(o);
    return 0;
}
'''

class VertexSignedness(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'a host C compiler is required; also exercised on Android with the NDK')
    def test_fetch_bits_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp); (p/'test.c').write_text(SOURCE,encoding='utf-8')
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-I'+str(ROOT/'nxnative/dm/android'),str(p/'test.c'),'-o',str(p/'test')],check=True)
            subprocess.run([str(p/'test')],check=True)

    @unittest.skipUnless(shutil.which('cc'), 'a host C compiler is required; also exercised on Android with the NDK')
    def test_bitcast_fold_skips_float_subnormal(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            (p / 'fold.c').write_text(BITCAST_FOLD_SOURCE, encoding='utf-8')
            subprocess.run(['cc', '-std=c11', '-Wall', '-Wextra', '-Werror', '-I' + str(ROOT / 'nxnative/dm/android'), str(p / 'fold.c'), '-o', str(p / 'fold')], check=True)
            spv_out = p / 'out.spv'
            subprocess.run([str(p / 'fold'), str(spv_out)], check=True)
            if shutil.which('spirv-val'):
                subprocess.run(['spirv-val', '--target-env', 'vulkan1.1', str(spv_out)], check=True)
