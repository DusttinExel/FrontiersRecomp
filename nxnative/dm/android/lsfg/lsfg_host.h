// SPDX-License-Identifier: GPL-3.0-or-later
// Adapter between BOTWRecompAndroid's pure-C LSFG files and nx2android's Vulkan backend (gfx_vk.h).
#pragma once
#include "../gfx_vk.h"
#include <pthread.h>
#include <stdio.h>

#define VKA_DECL(f) PFN_##f f;
#define VRED(...) VKLOG(__VA_ARGS__)
#define VLOG(...) VKLOG(__VA_ARGS__)

extern pthread_mutex_t g_vk_queue_mu;
static inline void lsfg_queue_lock(void) { pthread_mutex_lock(&g_vk_queue_mu); }
static inline void lsfg_queue_unlock(void) { pthread_mutex_unlock(&g_vk_queue_mu); }

// Map BOTWRecompAndroid's g_vk.* references to nx2android's V.* (vkdev_t).
typedef struct {
    VkDevice dev;
    VkPhysicalDevice phys;
    VkQueue queue;
    uint32_t qfam;
    VkPhysicalDeviceProperties props;
    int null_descriptors;
} lsfg_vk_shim_t;

static inline lsfg_vk_shim_t lsfg_vk_shim(void) {
    return (lsfg_vk_shim_t){
        .dev = V.dev,
        .phys = V.pd,
        .queue = V.q,
        .qfam = V.qf,
        .props = V.props,
        .null_descriptors = V.has_robust2,
    };
}
#define g_vk (lsfg_vk_shim())

static inline uint32_t vka_mem_type(uint32_t bits, VkMemoryPropertyFlags want, VkMemoryPropertyFlags avoid) {
    return vk_mem_type(bits, want, avoid);
}

static inline void vka_img_barrier(VkCommandBuffer cb, VkImage img, VkImageAspectFlags aspect, VkImageLayout from, VkImageLayout to) {
    VkImageMemoryBarrier b = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
        .srcAccessMask = VK_ACCESS_MEMORY_WRITE_BIT,
        .dstAccessMask = VK_ACCESS_MEMORY_READ_BIT | VK_ACCESS_MEMORY_WRITE_BIT,
        .oldLayout = from,
        .newLayout = to,
        .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .image = img,
        .subresourceRange = {aspect, 0, VK_REMAINING_MIP_LEVELS, 0, VK_REMAINING_ARRAY_LAYERS}
    };
    vkCmdPipelineBarrier(cb, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, 0, 0, NULL, 0, NULL, 1, &b);
}
