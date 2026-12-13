// SPDX-License-Identifier: GPL-3.0-or-later
// Lossless Scaling frame generation (LSFG) integration for nx2android's Vulkan present thread.
#include "lsfg_host.h"
#include "lsfg.h"
#include <stdatomic.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

static struct {
    int state;   // 0: uninitialized, 1: ready, -1: unavailable
    char reason[512], dll[512];
    lsfg_modules mods;
    lsfg_chain *chain;
    VkExtent2D ext;
    int flow;
    vkimg_t out[LSFG_MAX_GENERATIONS];
    VkCommandPool cpool;
    VkCommandBuffer cb;
    VkFence fence;
    lsfg_pacer pacer;
    uint64_t count;
    uint32_t warm_streak;
    int generating, no_room;
} F;

static _Atomic int g_lsfg_mode = 0;   // 0=Off, 1=2x, 2=3x
static _Atomic int g_dll_relook = 0, g_dll_reload = 0;

static double mono_s(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (double)t.tv_sec + (double)t.tv_nsec / 1e9;
}

static int env_int(const char *name, int def) {
    const char *e = getenv(name);
    return e && *e ? atoi(e) : def;
}

int vk_fg_get_mode(void) {
    const char *e = getenv("DM_LSFG");
    if (e && *e) {
        if (!atoi(e)) return 0;
        int m = env_int("DM_LSFG_MULT", 2);
        return m >= 3 ? 2 : 1;
    }
    return atomic_load(&g_lsfg_mode);
}

void vk_fg_set_mode(int mode) {
    if (mode < 0) mode = 0;
    if (mode > 2) mode = 2;
    atomic_store(&g_lsfg_mode, mode);
    setenv("DM_LSFG", mode > 0 ? "1" : "0", 1);
    if (mode == 1) setenv("DM_LSFG_MULT", "2", 1);
    else if (mode == 2) setenv("DM_LSFG_MULT", "3", 1);
}

const char *vk_fg_dll_path(void) {
    static char found[512];
    static int looked;
    if (atomic_exchange(&g_dll_relook, 0)) { looked = 0; found[0] = 0; }
    if (looked) return found[0] ? found : NULL;
    looked = 1;
    const char *e = getenv("DM_LSFG_DLL");
    if (e && *e) { snprintf(found, sizeof found, "%s", e); return found; }
    char own[512] = "";
    const char *root = getenv("DM_ROOT");
    if (root && *root) snprintf(own, sizeof own, "%s/Lossless.dll", root);
    const char *const places[] = {
        own,
        "/storage/emulated/0/LSFG/Lossless.dll",
        "/storage/emulated/0/Download/Lossless.dll",
        "/storage/emulated/0/Documents/Emulation/bios/Lossless.dll",
        "/storage/emulated/0/Lossless.dll",
    };
    struct stat sb;
    const char *seen = NULL;
    for (size_t i = 0; i < sizeof places / sizeof *places; i++) {
        if (!*places[i] || stat(places[i], &sb) != 0 || sb.st_size <= 0) continue;
        FILE *f = fopen(places[i], "rb");
        if (f) { fclose(f); snprintf(found, sizeof found, "%s", places[i]); return found; }
        if (!seen) seen = places[i];
    }
    if (seen) { snprintf(found, sizeof found, "%s", seen); return found; }
    return NULL;
}

int vk_fg_dll_readable(void) {
    const char *p = vk_fg_dll_path();
    if (!p || !*p) return 0;
    FILE *f = fopen(p, "rb");
    if (!f) return 0;
    fclose(f);
    return 1;
}

void vk_fg_dll_imported(void) {
    atomic_store(&g_dll_relook, 1);
    atomic_store(&g_dll_reload, 1);
}

static void unavailable(const char *why) {
    F.state = -1;
    snprintf(F.reason, sizeof F.reason, "%s", why);
    VKLOG("[lsfg] frame generation unavailable: %s", why);
}

static int device_ok(void) {
    if (!V.has_lsfg_features) {
        unavailable("GPU lacks Vulkan 1.2 Float16, scalarBlockLayout, or storage image extended formats");
        return 0;
    }
    VkFormat fmts[3] = {VK_FORMAT_R8G8B8A8_UNORM, VK_FORMAT_R8_UNORM, VK_FORMAT_R16G16B16A16_SFLOAT};
    for (int i = 0; i < 3; i++) {
        VkFormatProperties fp;
        vkGetPhysicalDeviceFormatProperties(V.pd, fmts[i], &fp);
        if (!(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT) ||
            !(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT)) {
            unavailable("GPU lacks storage/linear-sampled R8, RGBA8, or RGBA16F images");
            return 0;
        }
    }
    return 1;
}

static int load_dll(void) {
    if (atomic_exchange(&g_dll_reload, 0)) {
        F.state = 0; F.reason[0] = 0;
    }
    if (F.state) return F.state > 0;
    if (!device_ok()) return 0;
    const char *path = vk_fg_dll_path();
    if (!path) {
        unavailable("Lossless.dll not found (use Import Lossless.dll or place in Download/ or LSFG/)");
        return 0;
    }
    int r = lsfg_dll_load(path, &F.mods);
    if (r) {
        char msg[640];
        snprintf(msg, sizeof msg, "%s: %s", path, lsfg_status_name(r));
        unavailable(msg);
        return 0;
    }
    snprintf(F.dll, sizeof F.dll, "%s", path);
    VKLOG("[lsfg] loaded %d shaders from %s", F.mods.n, path);
    F.state = 1;
    return 1;
}

void vk_fg_teardown(void) {
    if (!F.chain && !F.out[0].img && !F.cpool) return;
    lsfg_queue_lock();
    vkQueueWaitIdle(V.q);
    lsfg_queue_unlock();
    if (F.chain) { lsfg_chain_free(F.chain); F.chain = NULL; }
    for (int i = 0; i < LSFG_MAX_GENERATIONS; i++) {
        if (F.out[i].full) vkDestroyImageView(V.dev, F.out[i].full, NULL);
        if (F.out[i].img) vkDestroyImage(V.dev, F.out[i].img, NULL);
        if (F.out[i].mem) vkFreeMemory(V.dev, F.out[i].mem, NULL);
        memset(&F.out[i], 0, sizeof F.out[i]);
    }
    if (F.fence) { vkDestroyFence(V.dev, F.fence, NULL); F.fence = VK_NULL_HANDLE; }
    if (F.cpool) { vkDestroyCommandPool(V.dev, F.cpool, NULL); F.cpool = VK_NULL_HANDLE; F.cb = VK_NULL_HANDLE; }
    lsfg_pacer_reset(&F.pacer);
    F.count = 0; F.warm_streak = 0; F.generating = 0; F.no_room = 0;
}

static int out_new(int i, VkExtent2D e) {
    vkimg_t *im = &F.out[i];
    memset(im, 0, sizeof *im);
    VkImageCreateInfo ci = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO,
        .imageType = VK_IMAGE_TYPE_2D,
        .format = VK_FORMAT_R8G8B8A8_UNORM,
        .extent = {e.width, e.height, 1},
        .mipLevels = 1,
        .arrayLayers = 1,
        .samples = VK_SAMPLE_COUNT_1_BIT,
        .tiling = VK_IMAGE_TILING_OPTIMAL,
        .usage = VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_SAMPLED_BIT |
                 VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
        .sharingMode = VK_SHARING_MODE_EXCLUSIVE,
        .initialLayout = VK_IMAGE_LAYOUT_UNDEFINED
    };
    if (vkCreateImage(V.dev, &ci, NULL, &im->img)) return 0;
    VkMemoryRequirements mr;
    vkGetImageMemoryRequirements(V.dev, im->img, &mr);
    uint32_t mt = vk_mem_type(mr.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT, 0);
    if (mt == UINT32_MAX) return 0;
    VkMemoryAllocateInfo ai = {VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, NULL, mr.size, mt};
    if (vkAllocateMemory(V.dev, &ai, NULL, &im->mem)) return 0;
    if (vkBindImageMemory(V.dev, im->img, im->mem, 0)) return 0;
    VkImageViewCreateInfo vi = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_VIEW_CREATE_INFO,
        .image = im->img,
        .viewType = VK_IMAGE_VIEW_TYPE_2D,
        .format = VK_FORMAT_R8G8B8A8_UNORM,
        .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}
    };
    if (vkCreateImageView(V.dev, &vi, NULL, &im->full)) return 0;
    im->fmt = VK_FORMAT_R8G8B8A8_UNORM;
    im->vtype = VK_IMAGE_VIEW_TYPE_2D;
    im->aspect = VK_IMAGE_ASPECT_COLOR_BIT;
    im->usage = ci.usage;
    im->w = e.width; im->h = e.height; im->d = 1;
    im->layers = 1; im->levels = 1; im->samples = 1;
    im->layout = VK_IMAGE_LAYOUT_GENERAL;
    return 1;
}

static int rebuild(VkExtent2D e, int flow) {
    vk_fg_teardown();
    VkCommandPoolCreateInfo cpi = {VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, NULL, VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, V.qf};
    if (vkCreateCommandPool(V.dev, &cpi, NULL, &F.cpool)) { vk_fg_teardown(); return 0; }
    VkCommandBufferAllocateInfo cai = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, NULL, F.cpool, VK_COMMAND_BUFFER_LEVEL_PRIMARY, 1};
    if (vkAllocateCommandBuffers(V.dev, &cai, &F.cb)) { vk_fg_teardown(); return 0; }
    VkFenceCreateInfo fci = {VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, NULL, VK_FENCE_CREATE_SIGNALED_BIT};
    if (vkCreateFence(V.dev, &fci, NULL, &F.fence)) { vk_fg_teardown(); return 0; }

    VkImage imgs[LSFG_MAX_GENERATIONS];
    VkImageView views[LSFG_MAX_GENERATIONS];
    for (int i = 0; i < LSFG_MAX_GENERATIONS; i++) {
        if (!out_new(i, e)) { vk_fg_teardown(); return 0; }
        imgs[i] = F.out[i].img;
        views[i] = F.out[i].full;
    }
    F.chain = lsfg_chain_new(&F.mods, e, flow ? flow / 100.0f : 1.0f, imgs, views);
    if (!F.chain) { vk_fg_teardown(); return 0; }
    F.ext = e; F.flow = flow;
    return 1;
}

int vk_fg_status(const char **why) {
    int on = vk_fg_get_mode() > 0;
    if (why) {
        *why = F.state < 0 ? F.reason
             : !on ? "off"
             : F.generating ? "generating"
             : F.no_room ? "no refresh room"
             : "waiting";
    }
    return F.state < 0 ? -1 : !on ? 0 : F.generating ? 1 : F.no_room ? 3 : 2;
}

int vk_fg_frame(vkimg_t *game, vkimg_t *gen_out[LSFG_MAX_GENERATIONS], uint64_t *hold_ns, uint64_t vsync_ns) {
    *hold_ns = 0;
    int mode = vk_fg_get_mode();
    if (!mode) {
        if (F.chain) vk_fg_teardown();
        F.generating = 0;
        return 0;
    }
    if (!load_dll()) return 0;
    if (!game || !game->img || game->aspect != VK_IMAGE_ASPECT_COLOR_BIT || game->samples > 1 || !game->w || !game->h) {
        F.generating = 0;
        return 0;
    }
    VkFormatProperties fp;
    vkGetPhysicalDeviceFormatProperties(V.pd, game->fmt, &fp);
    if (!(fp.optimalTilingFeatures & VK_FORMAT_FEATURE_BLIT_SRC_BIT)) {
        F.generating = 0;
        return 0;
    }
    int mult = mode >= 2 ? 3 : 2;
    int flow = env_int("DM_LSFG_FLOW", 75);
    if (flow && flow < 25) flow = 25;
    if (flow > 100) flow = 100;
    VkExtent2D e = {game->w, game->h};
    if (!F.chain || F.ext.width != e.width || F.ext.height != e.height || F.flow != flow) {
        if (!rebuild(e, flow)) { unavailable("LSFG chain creation failed"); return 0; }
    }

    lsfg_plan plan = lsfg_pacer_plan(&F.pacer, LSFG_MAX_GENERATIONS, mult, 0, mono_s());
    uint64_t count = F.count++;
    int warm = plan.warm && count + 1 >= 2;
    F.warm_streak = warm ? F.warm_streak + 1 : 0;
    size_t ng = warm && F.warm_streak >= 2 ? plan.generations : 0;
    if (ng > LSFG_MAX_GENERATIONS) ng = LSFG_MAX_GENERATIONS;
    double interval = F.pacer.smoothed_interval > 0 ? F.pacer.smoothed_interval : 1.0 / 30.0;
    if (ng && vsync_ns && env_int("DM_LSFG_REFRESH_CAP", 1)) {
        double n = interval * 1e9 / (double)vsync_ns;
        size_t fit = n < 1.9 ? 0 : (size_t)(n + 0.1) - 1;
        if (ng > fit) { ng = fit; F.pacer.issued = ng; }
        F.no_room = !ng;
    } else {
        F.no_room = 0;
    }

    vkWaitForFences(V.dev, 1, &F.fence, VK_TRUE, UINT64_MAX);
    vkResetFences(V.dev, 1, &F.fence);
    vkResetCommandBuffer(F.cb, 0);
    VkCommandBufferBeginInfo bi = {VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, NULL, VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT, NULL};
    if (vkBeginCommandBuffer(F.cb, &bi)) return 0;

    VkImageMemoryBarrier bar = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT,
        .dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT,
        .oldLayout = VK_IMAGE_LAYOUT_GENERAL,
        .newLayout = VK_IMAGE_LAYOUT_GENERAL,
        .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .image = game->img,
        .subresourceRange = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1}
    };
    vkCmdPipelineBarrier(F.cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &bar);
    VkImageBlit b = {
        {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {(int32_t)e.width, (int32_t)e.height, 1}},
        {VK_IMAGE_ASPECT_COLOR_BIT, 0, 0, 1}, {{0, 0, 0}, {(int32_t)e.width, (int32_t)e.height, 1}}
    };
    vkCmdBlitImage(F.cb, game->img, VK_IMAGE_LAYOUT_GENERAL, lsfg_chain_input(F.chain, count), VK_IMAGE_LAYOUT_GENERAL, 1, &b, VK_FILTER_NEAREST);
    if (warm) lsfg_chain_shared(F.chain, F.cb, count);
    for (size_t g = 0; g < ng; g++) lsfg_chain_generate(F.chain, F.cb, count, ng, g);
    vka_img_barrier(F.cb, game->img, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_GENERAL);
    for (size_t g = 0; g < ng; g++) vka_img_barrier(F.cb, F.out[g].img, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_GENERAL, VK_IMAGE_LAYOUT_GENERAL);
    if (vkEndCommandBuffer(F.cb)) return 0;

    VkSubmitInfo si = {VK_STRUCTURE_TYPE_SUBMIT_INFO, NULL, 0, NULL, NULL, 1, &F.cb, 0, NULL};
    lsfg_queue_lock();
    VkResult r = vkQueueSubmit(V.q, 1, &si, F.fence);
    lsfg_queue_unlock();
    if (r) { F.generating = 0; return 0; }
    vkWaitForFences(V.dev, 1, &F.fence, VK_TRUE, UINT64_MAX);

    for (size_t g = 0; g < ng; g++) gen_out[g] = &F.out[g];
    F.generating = ng > 0;
    *hold_ns = ng ? (uint64_t)(interval * 1e9 / (double)(ng + 1)) : 0;
    return (int)ng;
}
