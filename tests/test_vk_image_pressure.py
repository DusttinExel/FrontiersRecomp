"""Inject host and device allocation failures into the image allocator."""
from pathlib import Path
import tempfile
import shutil
import subprocess
import unittest


class ImagePressure(unittest.TestCase):
    @unittest.skipUnless(shutil.which('cc'), 'requires a C compiler')
    def test_block_fallback(self):
        src = (Path(__file__).resolve().parents[1] /
               'nxnative/dm/android/gfx_vk_core.c').read_text()
        body = src[src.index('enum { IMG_CLASSES'):src.index('void vk_defer_free_buffer(VkBuffer b, VkDeviceMemory m) {')]
        code = r"""
#include <stdint.h>
#include <stdlib.h>
#include <assert.h>
#include <pthread.h>
typedef uint64_t VkDeviceMemory, VkDeviceSize;
typedef int VkResult;
typedef struct { uint64_t size, alignment; } VkMemoryRequirements;
typedef struct { int kind; void *next; uint64_t allocationSize; unsigned type; } VkMemoryAllocateInfo;
enum { VK_NULL_HANDLE=0, VK_SUCCESS=0, VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO=1, VK_ERROR_OUT_OF_DEVICE_MEMORY=-2 };
static struct { int dev; } V;
static unsigned calls, freed, fail_host;
static int error;
static uint64_t limit;
static uint64_t vk_sys_ram_mb(void) { return 3642; }
static int vkAllocateMemory(int d, VkMemoryAllocateInfo *ai, void *p, VkDeviceMemory *m) {
    calls++;
    assert(ai->type==3);
    if (ai->allocationSize>limit) return error;
    *m=42;
    return 0;
}
static void vkFreeMemory(int d, VkDeviceMemory m, void *p) { assert(m==42); freed++; }
#define malloc(n) (fail_host==1 ? NULL : malloc(n))
#define calloc(n,z) (fail_host==2 ? NULL : calloc(n,z))
""" + body + r"""
int main(void) {
    VkMemoryRequirements r={6144,4096};
    void *a,*b;
    VkDeviceSize off;
    limit=r.size; error=-2;
    assert(vk_image_memory(&r,3,&off,&a)==42 && calls==2 && !a && !off);
    limit=0; calls=0;
    assert(!vk_image_memory(&r,3,&off,&a) && calls==2 && !a && !off);
    error=-4; calls=0;
    assert(!vk_image_memory(&r,3,&off,&a) && calls==1);
    limit=UINT64_MAX;
    for (fail_host=1;fail_host<=2;fail_host++) {
        calls=0;
        assert(vk_image_memory(&r,3,&off,&a)==42 && calls==1 && !a && !off);
    }
    fail_host=0; calls=0;
    assert(vk_image_memory(&r,3,&off,&a)==42 && a && !off);
    assert(vk_image_memory(&r,3,&off,&b)==42 && b && off==8192 && calls==1);
    img_sub_free(a); assert(!freed);
    img_sub_free(b); assert(freed==1);
}
"""
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / 'pressure'
            subprocess.run(['cc','-std=c11','-x','c','-','-o',exe,'-pthread'],
                           input=code,text=True,check=True)
            subprocess.run([exe],check=True,timeout=10)
