#include <pthread.h>
#include "v9_vcs.h"
#include "v9_avp_gen12.h"
#include "v9_hcp_vp9_gen12.h"

#define VK_NO_PROTOTYPES
#include <vulkan/vulkan.h>
#include <unistd.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

static inline uint32_t align_up(uint32_t v, uint32_t a) { return (v + a - 1) & ~(a - 1); }
static inline uint64_t align_up64(uint64_t v, uint64_t a) { return (v > UINT64_MAX - (a - 1)) ? UINT64_MAX : ((v + a - 1) & ~(a - 1)); }

struct V9Instance { int dummy; };
struct V9PhysDev  { V9Instance *inst; };
struct V9Queue    { uint32_t family; };
struct V9Device   { V9VcsCtx *vcs; V9Queue q0, q1; pthread_mutex_t sess_mtx = PTHREAD_MUTEX_INITIALIZER; std::vector<struct V9VidSess *> sessions; };
struct V9Mem      { V9VcsCtx *vcs; V9VcsBuf buf; bool mapped; bool is_host_imported; };
struct V9BufObj   { V9Buffer b; uint64_t size; V9Mem *mem; uint64_t mem_off; };
struct V9ImgObj   { V9Image img; VkFormat fmt; VkImageUsageFlags usage; V9Mem *mem; uint64_t mem_off; };
struct V9ImgView  { V9ImgObj *img_obj; };
struct V9Sem      { uint64_t value; bool is_timeline; };
struct V9Fence    { bool signaled; };
struct V9CmdPool  { V9Device *dev; };
struct V9VidSess  {
    VkVideoCodecOperationFlagBitsKHR op;
    V9Av1Session av1;
    V9Vp9Session vp9;
};
static bool v9_vp9_enabled(void) {
    if (getenv("V9VP9_DISABLE") ||
        access("/tmp/v9vp9-disable", F_OK) == 0 ||
        access("/Library/GPUBundles/v9vp9-disable", F_OK) == 0) {
        return false;
    }
    return true;
}
struct V9VidParams {
    StdVideoAV1SequenceHeader seq_hdr;
    StdVideoAV1TimingInfo timing;
    StdVideoAV1ColorConfig color;
    bool has_seq;
};
struct V9CmdBuf {
    V9Device *dev;
    V9VidSess *cur_sess;
    V9VidParams *cur_params;
    VkResult last_err;
};

static V9Image *resolve_image_view(VkImageView iv) {
    if (!iv) return nullptr;
    V9ImgView *v = reinterpret_cast<V9ImgView *>(iv);
    return v->img_obj ? &v->img_obj->img : nullptr;
}

static bool is_10bit_fmt(VkFormat f) {
    return f == VK_FORMAT_G10X6_B10X6R10X6_2PLANE_420_UNORM_3PACK16 ||
           f == VK_FORMAT_G16_B16R16_2PLANE_420_UNORM;
}

static VkResult VKAPI_CALL v9_vkCreateInstance(const VkInstanceCreateInfo *, const VkAllocationCallbacks *, VkInstance *out) {
    *out = reinterpret_cast<VkInstance>(new V9Instance{1});
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroyInstance(VkInstance inst, const VkAllocationCallbacks *) {
    delete reinterpret_cast<V9Instance *>(inst);
}
static VkResult VKAPI_CALL v9_vkEnumeratePhysicalDevices(VkInstance inst, uint32_t *cnt, VkPhysicalDevice *pds) {
    if (!pds) { *cnt = 1; return VK_SUCCESS; }
    if (*cnt >= 1) {
        static V9PhysDev pd;
        pd.inst = reinterpret_cast<V9Instance *>(inst);
        pds[0] = reinterpret_cast<VkPhysicalDevice>(&pd);
        *cnt = 1;
        return VK_SUCCESS;
    }
    return VK_INCOMPLETE;
}
static void VKAPI_CALL v9_vkGetPhysicalDeviceProperties(VkPhysicalDevice, VkPhysicalDeviceProperties *p) {
    memset(p, 0, sizeof(*p));
    p->apiVersion = VK_API_VERSION_1_3;
    p->driverVersion = 1;
    p->vendorID = 0x8086;
    p->deviceID = 0x46A6;
    p->deviceType = VK_PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU;
    snprintf(p->deviceName, sizeof(p->deviceName), "Intel(R) Iris(R) Xe Graphics (ADL GT2) [v9 IOAccel VCS0]");
    p->limits.maxImageDimension2D = 16384;
    p->limits.minMemoryMapAlignment = 4096;
    p->limits.nonCoherentAtomSize = 64;
    p->limits.optimalBufferCopyOffsetAlignment = 1;
    p->limits.optimalBufferCopyRowPitchAlignment = 1;
    p->limits.minUniformBufferOffsetAlignment = 64;
    p->limits.minStorageBufferOffsetAlignment = 64;
}
static void VKAPI_CALL v9_vkGetPhysicalDeviceProperties2(VkPhysicalDevice pd, VkPhysicalDeviceProperties2 *p2) {
    v9_vkGetPhysicalDeviceProperties(pd, &p2->properties);
    for (VkBaseOutStructure *s = (VkBaseOutStructure *)p2->pNext; s; s = s->pNext) {
        if (s->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_ID_PROPERTIES) {
            auto *id = (VkPhysicalDeviceIDProperties *)s;
            memset(id->deviceUUID, 0x46, sizeof(id->deviceUUID));
            memset(id->driverUUID, 0xA6, sizeof(id->driverUUID));
        } else if (s->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_PROPERTIES) {
            auto *p11 = (VkPhysicalDeviceVulkan11Properties *)s;
            p11->maxMemoryAllocationSize = 1ULL << 30;
        } else if (s->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_MEMORY_HOST_PROPERTIES_EXT) {
            auto *hp = (VkPhysicalDeviceExternalMemoryHostPropertiesEXT *)s;
            hp->minImportedHostPointerAlignment = 64;
        }
    }
}
static void VKAPI_CALL v9_vkGetPhysicalDeviceFeatures2(VkPhysicalDevice, VkPhysicalDeviceFeatures2 *f2) {
    memset(&f2->features, 0, sizeof(f2->features));
    for (VkBaseOutStructure *s = (VkBaseOutStructure *)f2->pNext; s; s = s->pNext) {
        if (s->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_1_FEATURES) {
            auto *f11 = (VkPhysicalDeviceVulkan11Features *)s;
            f11->samplerYcbcrConversion = VK_TRUE;
        } else if (s->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES) {
            auto *f12 = (VkPhysicalDeviceVulkan12Features *)s;
            f12->timelineSemaphore = VK_TRUE;
            f12->hostQueryReset = VK_TRUE;
            f12->bufferDeviceAddress = VK_TRUE;
            f12->scalarBlockLayout = VK_TRUE;
        } else if (s->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_3_FEATURES) {
            auto *f13 = (VkPhysicalDeviceVulkan13Features *)s;
            f13->synchronization2 = VK_TRUE;
            f13->maintenance4 = VK_TRUE;
        } else if (s->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VIDEO_MAINTENANCE_1_FEATURES_KHR) {
            auto *vm1 = (VkPhysicalDeviceVideoMaintenance1FeaturesKHR *)s;
            vm1->videoMaintenance1 = VK_TRUE;
        } else if (s->sType == VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VIDEO_DECODE_VP9_FEATURES_KHR) {
            auto *fvp9 = (VkPhysicalDeviceVideoDecodeVP9FeaturesKHR *)s;
            fvp9->videoDecodeVP9 = v9_vp9_enabled() ? VK_TRUE : VK_FALSE;
        }
    }
}
static void VKAPI_CALL v9_vkGetPhysicalDeviceMemoryProperties(VkPhysicalDevice, VkPhysicalDeviceMemoryProperties *mp) {
    memset(mp, 0, sizeof(*mp));
    mp->memoryHeapCount = 1;
    mp->memoryHeaps[0].size = 4ULL << 30;
    mp->memoryHeaps[0].flags = VK_MEMORY_HEAP_DEVICE_LOCAL_BIT;
    mp->memoryTypeCount = 1;
    mp->memoryTypes[0].heapIndex = 0;
    mp->memoryTypes[0].propertyFlags = VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT |
                                       VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT |
                                       VK_MEMORY_PROPERTY_HOST_COHERENT_BIT |
                                       VK_MEMORY_PROPERTY_HOST_CACHED_BIT;
}
static void VKAPI_CALL v9_vkGetPhysicalDeviceQueueFamilyProperties(VkPhysicalDevice, uint32_t *cnt, VkQueueFamilyProperties *qp) {
    if (!qp) { *cnt = 2; return; }
    uint32_t n = std::min(*cnt, 2u);
    memset(qp, 0, n * sizeof(*qp));
    if (n >= 1) {
        qp[0].queueFlags = VK_QUEUE_GRAPHICS_BIT | VK_QUEUE_COMPUTE_BIT | VK_QUEUE_TRANSFER_BIT;
        qp[0].queueCount = 1;
        qp[0].timestampValidBits = 36;
        qp[0].minImageTransferGranularity = {1, 1, 1};
    }
    if (n >= 2) {
        qp[1].queueFlags = VK_QUEUE_VIDEO_DECODE_BIT_KHR;
        qp[1].queueCount = 1;
        qp[1].timestampValidBits = 36;
        qp[1].minImageTransferGranularity = {1, 1, 1};
    }
    *cnt = n;
}
static void VKAPI_CALL v9_vkGetPhysicalDeviceQueueFamilyProperties2(VkPhysicalDevice pd, uint32_t *cnt, VkQueueFamilyProperties2 *qp2) {
    if (!qp2) { *cnt = 2; return; }
    VkQueueFamilyProperties tmp[2];
    uint32_t n = std::min(*cnt, 2u);
    v9_vkGetPhysicalDeviceQueueFamilyProperties(pd, &n, tmp);
    for (uint32_t i = 0; i < n; i++) {
        qp2[i].queueFamilyProperties = tmp[i];
        for (VkBaseOutStructure *s = (VkBaseOutStructure *)qp2[i].pNext; s; s = s->pNext) {
            if (s->sType == VK_STRUCTURE_TYPE_QUEUE_FAMILY_VIDEO_PROPERTIES_KHR) {
                auto *vp = (VkQueueFamilyVideoPropertiesKHR *)s;
                VkVideoCodecOperationFlagsKHR ops = VK_VIDEO_CODEC_OPERATION_DECODE_AV1_BIT_KHR;
                if (v9_vp9_enabled()) ops |= VK_VIDEO_CODEC_OPERATION_DECODE_VP9_BIT_KHR;
                vp->videoCodecOperations = (i == 1) ? ops : 0;
            }
        }
    }
    *cnt = n;
}
static VkResult VKAPI_CALL v9_vkEnumerateDeviceExtensionProperties(VkPhysicalDevice, const char *, uint32_t *cnt, VkExtensionProperties *props) {
    static const char *exts_all[] = {
        "VK_KHR_video_queue",
        "VK_KHR_video_decode_queue",
        "VK_KHR_video_decode_av1",
        "VK_KHR_video_decode_vp9",
        "VK_KHR_video_maintenance1",
        "VK_KHR_sampler_ycbcr_conversion",
        "VK_KHR_synchronization2",
        "VK_KHR_timeline_semaphore",
        "VK_EXT_external_memory_host",
    };
    static const char *exts_no_vp9[] = {
        "VK_KHR_video_queue",
        "VK_KHR_video_decode_queue",
        "VK_KHR_video_decode_av1",
        "VK_KHR_video_maintenance1",
        "VK_KHR_sampler_ycbcr_conversion",
        "VK_KHR_synchronization2",
        "VK_KHR_timeline_semaphore",
        "VK_EXT_external_memory_host",
    };
    const bool vp9 = v9_vp9_enabled();
    const char *const *exts = vp9 ? exts_all : exts_no_vp9;
    uint32_t total = vp9 ? (uint32_t)(sizeof(exts_all) / sizeof(exts_all[0]))
                         : (uint32_t)(sizeof(exts_no_vp9) / sizeof(exts_no_vp9[0]));
    if (!props) { *cnt = total; return VK_SUCCESS; }
    uint32_t n = std::min(*cnt, total);
    for (uint32_t i = 0; i < n; i++) {
        memset(&props[i], 0, sizeof(props[i]));
        strncpy(props[i].extensionName, exts[i], VK_MAX_EXTENSION_NAME_SIZE - 1);
        props[i].specVersion = 1;
    }
    *cnt = n;
    return (n < total) ? VK_INCOMPLETE : VK_SUCCESS;
}
static void VKAPI_CALL v9_vkGetPhysicalDeviceFormatProperties2(VkPhysicalDevice, VkFormat fmt, VkFormatProperties2 *fp2) {
    memset(&fp2->formatProperties, 0, sizeof(fp2->formatProperties));
    VkFormatFeatureFlags f = VK_FORMAT_FEATURE_TRANSFER_SRC_BIT | VK_FORMAT_FEATURE_TRANSFER_DST_BIT |
                             VK_FORMAT_FEATURE_SAMPLED_IMAGE_BIT | VK_FORMAT_FEATURE_STORAGE_IMAGE_BIT |
                             VK_FORMAT_FEATURE_SAMPLED_IMAGE_FILTER_LINEAR_BIT |
                             VK_FORMAT_FEATURE_COSITED_CHROMA_SAMPLES_BIT |
                             VK_FORMAT_FEATURE_MIDPOINT_CHROMA_SAMPLES_BIT |
                             VK_FORMAT_FEATURE_DISJOINT_BIT;
    if (fmt == VK_FORMAT_G8_B8R8_2PLANE_420_UNORM || is_10bit_fmt(fmt)) {
        f |= VK_FORMAT_FEATURE_VIDEO_DECODE_OUTPUT_BIT_KHR | VK_FORMAT_FEATURE_VIDEO_DECODE_DPB_BIT_KHR;
    }
    fp2->formatProperties.optimalTilingFeatures = f;
    fp2->formatProperties.linearTilingFeatures = f;
    fp2->formatProperties.bufferFeatures = VK_FORMAT_FEATURE_TRANSFER_SRC_BIT | VK_FORMAT_FEATURE_TRANSFER_DST_BIT;
    for (VkBaseOutStructure *s = (VkBaseOutStructure *)fp2->pNext; s; s = s->pNext) {
        if (s->sType == VK_STRUCTURE_TYPE_FORMAT_PROPERTIES_3) {
            auto *fp3 = (VkFormatProperties3 *)s;
            fp3->optimalTilingFeatures = (VkFormatFeatureFlags2)f;
            fp3->linearTilingFeatures = (VkFormatFeatureFlags2)f;
        }
    }
}
static VkResult VKAPI_CALL v9_vkGetPhysicalDeviceImageFormatProperties2(VkPhysicalDevice, const VkPhysicalDeviceImageFormatInfo2 *, VkImageFormatProperties2 *out) {
    memset(&out->imageFormatProperties, 0, sizeof(out->imageFormatProperties));
    out->imageFormatProperties.maxExtent = {4096, 4096, 1};
    out->imageFormatProperties.maxMipLevels = 1;
    out->imageFormatProperties.maxArrayLayers = 16;
    out->imageFormatProperties.sampleCounts = VK_SAMPLE_COUNT_1_BIT;
    out->imageFormatProperties.maxResourceSize = 1ULL << 30;
    return VK_SUCCESS;
}
static VkResult VKAPI_CALL v9_vkGetPhysicalDeviceVideoCapabilitiesKHR(VkPhysicalDevice, const VkVideoProfileInfoKHR *prof, VkVideoCapabilitiesKHR *caps) {
    const bool is_av1 = (prof->videoCodecOperation == VK_VIDEO_CODEC_OPERATION_DECODE_AV1_BIT_KHR);
    const bool is_vp9 = (prof->videoCodecOperation == VK_VIDEO_CODEC_OPERATION_DECODE_VP9_BIT_KHR) && v9_vp9_enabled();
    if (!is_av1 && !is_vp9)
        return VK_ERROR_VIDEO_PROFILE_OPERATION_NOT_SUPPORTED_KHR;
    if (prof->chromaSubsampling != VK_VIDEO_CHROMA_SUBSAMPLING_420_BIT_KHR)
        return VK_ERROR_VIDEO_PROFILE_FORMAT_NOT_SUPPORTED_KHR;
    if (prof->lumaBitDepth != VK_VIDEO_COMPONENT_BIT_DEPTH_8_BIT_KHR &&
        prof->lumaBitDepth != VK_VIDEO_COMPONENT_BIT_DEPTH_10_BIT_KHR)
        return VK_ERROR_VIDEO_PROFILE_FORMAT_NOT_SUPPORTED_KHR;

    if (is_vp9) {
        for (const VkBaseInStructure *p = (const VkBaseInStructure *)prof->pNext; p; p = p->pNext) {
            if (p->sType == VK_STRUCTURE_TYPE_VIDEO_DECODE_VP9_PROFILE_INFO_KHR) {
                auto *vp9p = (const VkVideoDecodeVP9ProfileInfoKHR *)p;
                if (vp9p->stdProfile != STD_VIDEO_VP9_PROFILE_0 &&
                    vp9p->stdProfile != STD_VIDEO_VP9_PROFILE_2)
                    return VK_ERROR_VIDEO_PROFILE_FORMAT_NOT_SUPPORTED_KHR;
                if (vp9p->stdProfile == STD_VIDEO_VP9_PROFILE_0 &&
                    prof->lumaBitDepth != VK_VIDEO_COMPONENT_BIT_DEPTH_8_BIT_KHR)
                    return VK_ERROR_VIDEO_PROFILE_FORMAT_NOT_SUPPORTED_KHR;
                if (vp9p->stdProfile == STD_VIDEO_VP9_PROFILE_2 &&
                    prof->lumaBitDepth != VK_VIDEO_COMPONENT_BIT_DEPTH_10_BIT_KHR)
                    return VK_ERROR_VIDEO_PROFILE_FORMAT_NOT_SUPPORTED_KHR;
            }
        }
    }

    caps->flags = VK_VIDEO_CAPABILITY_SEPARATE_REFERENCE_IMAGES_BIT_KHR;
    caps->minBitstreamBufferOffsetAlignment = 4096;
    caps->minBitstreamBufferSizeAlignment = 4096;
    caps->pictureAccessGranularity = {64, 64};
    caps->minCodedExtent = {16, 16};
    caps->maxCodedExtent = {4096, 4096};
    if (is_vp9) {
        caps->maxDpbSlots = STD_VIDEO_VP9_NUM_REF_FRAMES + 4;
        caps->maxActiveReferencePictures = STD_VIDEO_VP9_REFS_PER_FRAME;
        strncpy(caps->stdHeaderVersion.extensionName, VK_STD_VULKAN_VIDEO_CODEC_VP9_DECODE_EXTENSION_NAME, VK_MAX_EXTENSION_NAME_SIZE - 1);
        caps->stdHeaderVersion.specVersion = VK_STD_VULKAN_VIDEO_CODEC_VP9_DECODE_SPEC_VERSION;
    } else {
        caps->maxDpbSlots = 9;
        caps->maxActiveReferencePictures = 8;
        strncpy(caps->stdHeaderVersion.extensionName, VK_STD_VULKAN_VIDEO_CODEC_AV1_DECODE_EXTENSION_NAME, VK_MAX_EXTENSION_NAME_SIZE - 1);
        caps->stdHeaderVersion.specVersion = VK_STD_VULKAN_VIDEO_CODEC_AV1_DECODE_SPEC_VERSION;
    }

    for (VkBaseOutStructure *s = (VkBaseOutStructure *)caps->pNext; s; s = s->pNext) {
        if (s->sType == VK_STRUCTURE_TYPE_VIDEO_DECODE_CAPABILITIES_KHR) {
            auto *dc = (VkVideoDecodeCapabilitiesKHR *)s;
            dc->flags = VK_VIDEO_DECODE_CAPABILITY_DPB_AND_OUTPUT_COINCIDE_BIT_KHR;
        } else if (s->sType == VK_STRUCTURE_TYPE_VIDEO_DECODE_AV1_CAPABILITIES_KHR) {
            auto *ac = (VkVideoDecodeAV1CapabilitiesKHR *)s;
            ac->maxLevel = STD_VIDEO_AV1_LEVEL_5_1;
        } else if (s->sType == VK_STRUCTURE_TYPE_VIDEO_DECODE_VP9_CAPABILITIES_KHR) {
            auto *vc = (VkVideoDecodeVP9CapabilitiesKHR *)s;
            vc->maxLevel = STD_VIDEO_VP9_LEVEL_6_2;
        }
    }
    return VK_SUCCESS;
}
static VkResult VKAPI_CALL v9_vkGetPhysicalDeviceVideoFormatPropertiesKHR(VkPhysicalDevice, const VkPhysicalDeviceVideoFormatInfoKHR *info, uint32_t *cnt, VkVideoFormatPropertiesKHR *props) {
    bool want_10 = false;
    for (const VkBaseInStructure *s = (const VkBaseInStructure *)info->pNext; s; s = s->pNext) {
        if (s->sType == VK_STRUCTURE_TYPE_VIDEO_PROFILE_LIST_INFO_KHR) {
            auto *pl = (const VkVideoProfileListInfoKHR *)s;
            if (pl->profileCount > 0 && pl->pProfiles[0].lumaBitDepth == VK_VIDEO_COMPONENT_BIT_DEPTH_10_BIT_KHR)
                want_10 = true;
        }
    }
    if (!props) { *cnt = 1; return VK_SUCCESS; }
    if (*cnt >= 1) {
        props[0].format = want_10 ? VK_FORMAT_G10X6_B10X6R10X6_2PLANE_420_UNORM_3PACK16 : VK_FORMAT_G8_B8R8_2PLANE_420_UNORM;
        props[0].componentMapping = {VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY, VK_COMPONENT_SWIZZLE_IDENTITY};
        props[0].imageCreateFlags = 0;
        props[0].imageType = VK_IMAGE_TYPE_2D;
        props[0].imageTiling = VK_IMAGE_TILING_OPTIMAL;
        props[0].imageUsageFlags = info->imageUsage | VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT;
        *cnt = 1;
        return VK_SUCCESS;
    }
    return VK_INCOMPLETE;
}

static VkResult VKAPI_CALL v9_vkCreateDevice(VkPhysicalDevice, const VkDeviceCreateInfo *, const VkAllocationCallbacks *, VkDevice *out) {
    V9VcsCtx *vcs = v9_vcs_open();
    if (!vcs) return VK_ERROR_INITIALIZATION_FAILED;
    auto *d = new V9Device{vcs, {0}, {1}};
    *out = reinterpret_cast<VkDevice>(d);
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroyDevice(VkDevice dev, const VkAllocationCallbacks *) {
    auto *d = reinterpret_cast<V9Device *>(dev);
    if (!d) return;
    v9_vcs_close(d->vcs);
    delete d;
}
static void VKAPI_CALL v9_vkGetDeviceQueue(VkDevice dev, uint32_t qf, uint32_t, VkQueue *out) {
    auto *d = reinterpret_cast<V9Device *>(dev);
    *out = reinterpret_cast<VkQueue>(qf == 1 ? &d->q1 : &d->q0);
}
static VkResult VKAPI_CALL v9_vkDeviceWaitIdle(VkDevice) { return VK_SUCCESS; }

static VkResult VKAPI_CALL v9_vkAllocateMemory(VkDevice dev, const VkMemoryAllocateInfo *info, const VkAllocationCallbacks *, VkDeviceMemory *out) {
    auto *d = reinterpret_cast<V9Device *>(dev);
    for (const VkBaseInStructure *s = (const VkBaseInStructure *)info->pNext; s; s = s->pNext) {
        if (s->sType == VK_STRUCTURE_TYPE_IMPORT_MEMORY_HOST_POINTER_INFO_EXT) {
            auto *imp = (const VkImportMemoryHostPointerInfoEXT *)s;
            if (!imp->pHostPointer) return VK_ERROR_INVALID_EXTERNAL_HANDLE;
            auto *m = new V9Mem{d->vcs, {}, false, true};
            m->buf.cpu = imp->pHostPointer;
            m->buf.size = info->allocationSize;
            *out = reinterpret_cast<VkDeviceMemory>(m);
            return VK_SUCCESS;
        }
    }
    auto *m = new V9Mem{d->vcs, {}, false, false};
    if (v9_vcs_alloc(d->vcs, std::max<uint64_t>(info->allocationSize, 4096), &m->buf) != 0) {
        delete m;
        return VK_ERROR_OUT_OF_DEVICE_MEMORY;
    }
    // macOS kernel IOAccelResourceCreate already returns zeroed pages; skip redundant 250MB+ CPU memset on large DPB pools.
    if (m->buf.size <= (1024ULL * 1024ULL)) {
        memset(m->buf.cpu, 0, m->buf.size);
    }
    *out = reinterpret_cast<VkDeviceMemory>(m);
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkFreeMemory(VkDevice, VkDeviceMemory mem, const VkAllocationCallbacks *) {
    auto *m = reinterpret_cast<V9Mem *>(mem);
    if (!m) return;
    if (!m->is_host_imported) v9_vcs_free(m->vcs, &m->buf);
    delete m;
}
static VkResult VKAPI_CALL v9_vkGetMemoryHostPointerPropertiesEXT(
    VkDevice, VkExternalMemoryHandleTypeFlagBits, const void *,
    VkMemoryHostPointerPropertiesEXT *props) {
    if (props) props->memoryTypeBits = 1;
    return VK_SUCCESS;
}
static VkResult VKAPI_CALL v9_vkMapMemory(VkDevice, VkDeviceMemory mem, VkDeviceSize off, VkDeviceSize, VkMemoryMapFlags, void **pp) {
    auto *m = reinterpret_cast<V9Mem *>(mem);
    *pp = (uint8_t *)m->buf.cpu + off;
    m->mapped = true;
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkUnmapMemory(VkDevice, VkDeviceMemory mem) {
    auto *m = reinterpret_cast<V9Mem *>(mem);
    if (m) m->mapped = false;
}
static VkResult VKAPI_CALL v9_vkFlushMappedMemoryRanges(VkDevice, uint32_t, const VkMappedMemoryRange *) { return VK_SUCCESS; }
static VkResult VKAPI_CALL v9_vkInvalidateMappedMemoryRanges(VkDevice, uint32_t, const VkMappedMemoryRange *) { return VK_SUCCESS; }

static VkResult VKAPI_CALL v9_vkCreateBuffer(VkDevice, const VkBufferCreateInfo *info, const VkAllocationCallbacks *, VkBuffer *out) {
    auto *b = new V9BufObj{{}, info->size, nullptr, 0};
    b->b.req_size = info->size;
    *out = reinterpret_cast<VkBuffer>(b);
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroyBuffer(VkDevice, VkBuffer buf, const VkAllocationCallbacks *) {
    delete reinterpret_cast<V9BufObj *>(buf);
}
static void VKAPI_CALL v9_vkGetBufferMemoryRequirements2(VkDevice, const VkBufferMemoryRequirementsInfo2 *info, VkMemoryRequirements2 *req) {
    auto *b = reinterpret_cast<V9BufObj *>(info->buffer);
    req->memoryRequirements.size = align_up64(b->size, 64ULL);
    req->memoryRequirements.alignment = 64;
    req->memoryRequirements.memoryTypeBits = 1;
}
static VkResult VKAPI_CALL v9_vkBindBufferMemory(VkDevice, VkBuffer buf, VkDeviceMemory mem, VkDeviceSize off) {
    auto *b = reinterpret_cast<V9BufObj *>(buf);
    auto *m = reinterpret_cast<V9Mem *>(mem);
    if (!b || !m || off > m->buf.size) return VK_ERROR_INITIALIZATION_FAILED;
    b->mem = m;
    b->mem_off = off;
    b->b.buf = m->buf;
    b->b.buf.size = m->buf.size - off; // R3-P1-D7: subtract offset from visible buffer size
    b->b.buf.cpu = (uint8_t *)m->buf.cpu + off;
    return VK_SUCCESS;
}
static VkDeviceAddress VKAPI_CALL v9_vkGetBufferDeviceAddress(VkDevice, const VkBufferDeviceAddressInfo *info) {
    // R3-P1-D10: never leak host heap pointer as a GPU device address.
    (void)info;
    return 0;
}

static VkResult VKAPI_CALL v9_vkCreateImage(VkDevice dev, const VkImageCreateInfo *info, const VkAllocationCallbacks *, VkImage *out) {
    auto *d = reinterpret_cast<V9Device *>(dev);
    auto *obj = new V9ImgObj{};
    obj->fmt = info->format;
    obj->usage = info->usage;
    obj->img.width = info->extent.width;
    obj->img.height = info->extent.height;
    obj->img.is_10bit = is_10bit_fmt(info->format);
    uint32_t bpp = obj->img.is_10bit ? 2u : 1u;
    obj->img.pitch = align_up(info->extent.width * bpp, 128u);
    obj->img.uv_y_off = align_up(info->extent.height, 32u);
    obj->img.uv_byte_off = obj->img.pitch * obj->img.uv_y_off;

    // Allocate per-picture DMV and backward-CDF buffers for video images
    if (info->extent.width == 0 || info->extent.height == 0 || info->extent.width > 16384u || info->extent.height > 16384u) {
        delete obj;
        return VK_ERROR_OUT_OF_DEVICE_MEMORY;
    }
    uint64_t dmv_sz = align_up64((uint64_t)align_up(info->extent.width, 128) * align_up(info->extent.height, 128) / 8ULL, 65536ULL);
    if (v9_vcs_alloc(d->vcs, dmv_sz, &obj->img.dmv_buf) != 0 ||
        v9_vcs_alloc(d->vcs, 16384, &obj->img.cdf_buf) != 0) {
        v9_vcs_free(d->vcs, &obj->img.dmv_buf);
        v9_vcs_free(d->vcs, &obj->img.cdf_buf);
        delete obj;
        return VK_ERROR_OUT_OF_DEVICE_MEMORY;
    }
    memset(obj->img.dmv_buf.cpu, 0, obj->img.dmv_buf.size);
    memset(obj->img.cdf_buf.cpu, 0, obj->img.cdf_buf.size);
    *out = reinterpret_cast<VkImage>(obj);
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroyImage(VkDevice dev, VkImage img, const VkAllocationCallbacks *) {
    auto *d = reinterpret_cast<V9Device *>(dev);
    auto *obj = reinterpret_cast<V9ImgObj *>(img);
    if (!obj) return;
    // P1-U14: scrub raw prev_refs pointers across all active video sessions before freeing V9ImgObj.
    if (d) {
        pthread_mutex_lock(&d->sess_mtx);
        for (V9VidSess *vs : d->sessions) {
            if (!vs) continue;
            for (int slot = 0; slot < 16; ++slot) {
                if (vs->op == VK_VIDEO_CODEC_OPERATION_DECODE_VP9_BIT_KHR) {
                    if (vs->vp9.prev_refs[slot].img == &obj->img) vs->vp9.prev_refs[slot].img = nullptr;
                } else {
                    if (vs->av1.prev_refs[slot].img == &obj->img) vs->av1.prev_refs[slot].img = nullptr;
                }
            }
        }
        pthread_mutex_unlock(&d->sess_mtx);
    }
    v9_vcs_free(d->vcs, &obj->img.dmv_buf);
    v9_vcs_free(d->vcs, &obj->img.cdf_buf);
    delete obj;
}
static void VKAPI_CALL v9_vkGetImageMemoryRequirements2(VkDevice, const VkImageMemoryRequirementsInfo2 *info, VkMemoryRequirements2 *req) {
    auto *obj = reinterpret_cast<V9ImgObj *>(info->image);
    uint32_t uv_h = align_up((obj->img.height + 1) / 2, 32u);
    uint64_t total = (uint64_t)obj->img.pitch * ((uint64_t)obj->img.uv_y_off + uv_h);
    req->memoryRequirements.size = align_up64(total, 4096ULL);
    req->memoryRequirements.alignment = 4096;
    req->memoryRequirements.memoryTypeBits = 1;
}
static VkResult VKAPI_CALL v9_vkBindImageMemory2(VkDevice, uint32_t cnt, const VkBindImageMemoryInfo *infos) {
    if (cnt > 0 && !infos) return VK_ERROR_INITIALIZATION_FAILED;
    for (uint32_t i = 0; i < cnt; i++) {
        auto *obj = reinterpret_cast<V9ImgObj *>(infos[i].image);
        auto *m = reinterpret_cast<V9Mem *>(infos[i].memory);
        if (!obj || !m || infos[i].memoryOffset > m->buf.size) return VK_ERROR_INITIALIZATION_FAILED;
        obj->mem = m;
        obj->mem_off = infos[i].memoryOffset;
        obj->img.buf = m->buf;
        obj->img.buf.size = m->buf.size - infos[i].memoryOffset;
        obj->img.buf.cpu = (uint8_t *)m->buf.cpu + infos[i].memoryOffset;
    }
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkGetImageSubresourceLayout(VkDevice, VkImage img, const VkImageSubresource *sub, VkSubresourceLayout *out) {
    auto *obj = reinterpret_cast<V9ImgObj *>(img);
    memset(out, 0, sizeof(*out));
    bool is_plane1 = (sub->aspectMask & VK_IMAGE_ASPECT_PLANE_1_BIT) != 0;
    out->offset = is_plane1 ? obj->img.uv_byte_off : 0;
    out->rowPitch = obj->img.pitch;
    uint32_t h = is_plane1 ? align_up((obj->img.height + 1) / 2, 32u) : obj->img.uv_y_off;
    out->size = (uint64_t)obj->img.pitch * h;
}
static VkResult VKAPI_CALL v9_vkCreateImageView(VkDevice, const VkImageViewCreateInfo *info, const VkAllocationCallbacks *, VkImageView *out) {
    *out = reinterpret_cast<VkImageView>(new V9ImgView{reinterpret_cast<V9ImgObj *>(info->image)});
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroyImageView(VkDevice, VkImageView iv, const VkAllocationCallbacks *) {
    delete reinterpret_cast<V9ImgView *>(iv);
}

static VkResult VKAPI_CALL v9_vkCreateSemaphore(VkDevice, const VkSemaphoreCreateInfo *info, const VkAllocationCallbacks *, VkSemaphore *out) {
    auto *sem = new V9Sem{0, false};
    for (const VkBaseInStructure *s = (const VkBaseInStructure *)info->pNext; s; s = s->pNext) {
        if (s->sType == VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO) {
            auto *ti = (const VkSemaphoreTypeCreateInfo *)s;
            sem->is_timeline = (ti->semaphoreType == VK_SEMAPHORE_TYPE_TIMELINE);
            sem->value = ti->initialValue;
        }
    }
    *out = reinterpret_cast<VkSemaphore>(sem);
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroySemaphore(VkDevice, VkSemaphore s, const VkAllocationCallbacks *) { delete reinterpret_cast<V9Sem *>(s); }
static VkResult VKAPI_CALL v9_vkWaitSemaphores(VkDevice, const VkSemaphoreWaitInfo *, uint64_t) { return VK_SUCCESS; }

static VkResult VKAPI_CALL v9_vkCreateFence(VkDevice, const VkFenceCreateInfo *info, const VkAllocationCallbacks *, VkFence *out) {
    *out = reinterpret_cast<VkFence>(new V9Fence{(info->flags & VK_FENCE_CREATE_SIGNALED_BIT) != 0});
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroyFence(VkDevice, VkFence f, const VkAllocationCallbacks *) { delete reinterpret_cast<V9Fence *>(f); }
static VkResult VKAPI_CALL v9_vkResetFences(VkDevice, uint32_t cnt, const VkFence *fs) {
    for (uint32_t i = 0; i < cnt; i++) reinterpret_cast<V9Fence *>(fs[i])->signaled = false;
    return VK_SUCCESS;
}
static VkResult VKAPI_CALL v9_vkWaitForFences(VkDevice, uint32_t, const VkFence *, VkBool32, uint64_t) { return VK_SUCCESS; }
static VkResult VKAPI_CALL v9_vkGetFenceStatus(VkDevice, VkFence f) {
    return reinterpret_cast<V9Fence *>(f)->signaled ? VK_SUCCESS : VK_NOT_READY;
}

static VkResult VKAPI_CALL v9_vkCreateCommandPool(VkDevice dev, const VkCommandPoolCreateInfo *, const VkAllocationCallbacks *, VkCommandPool *out) {
    *out = reinterpret_cast<VkCommandPool>(new V9CmdPool{reinterpret_cast<V9Device *>(dev)});
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroyCommandPool(VkDevice, VkCommandPool p, const VkAllocationCallbacks *) { delete reinterpret_cast<V9CmdPool *>(p); }
static VkResult VKAPI_CALL v9_vkAllocateCommandBuffers(VkDevice dev, const VkCommandBufferAllocateInfo *info, VkCommandBuffer *out) {
    auto *d = reinterpret_cast<V9Device *>(dev);
    for (uint32_t i = 0; i < info->commandBufferCount; i++)
        out[i] = reinterpret_cast<VkCommandBuffer>(new V9CmdBuf{d, nullptr, nullptr, VK_SUCCESS});
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkFreeCommandBuffers(VkDevice, VkCommandPool, uint32_t cnt, const VkCommandBuffer *cbs) {
    for (uint32_t i = 0; i < cnt; i++) delete reinterpret_cast<V9CmdBuf *>(cbs[i]);
}
static VkResult VKAPI_CALL v9_vkBeginCommandBuffer(VkCommandBuffer cb, const VkCommandBufferBeginInfo *) {
    auto *c = reinterpret_cast<V9CmdBuf *>(cb);
    if (c) c->last_err = VK_SUCCESS;
    return VK_SUCCESS;
}
static VkResult VKAPI_CALL v9_vkEndCommandBuffer(VkCommandBuffer cb) {
    auto *c = reinterpret_cast<V9CmdBuf *>(cb);
    return c ? c->last_err : VK_SUCCESS;
}
static void VKAPI_CALL v9_vkCmdPipelineBarrier(VkCommandBuffer, VkPipelineStageFlags, VkPipelineStageFlags, VkDependencyFlags, uint32_t, const VkMemoryBarrier *, uint32_t, const VkBufferMemoryBarrier *, uint32_t, const VkImageMemoryBarrier *) {}
static void VKAPI_CALL v9_vkCmdPipelineBarrier2(VkCommandBuffer, const VkDependencyInfo *) {}

static VkResult VKAPI_CALL v9_vkQueueSubmit(VkQueue, uint32_t, const VkSubmitInfo *, VkFence fence) {
    if (fence) reinterpret_cast<V9Fence *>(fence)->signaled = true;
    return VK_SUCCESS;
}
static VkResult VKAPI_CALL v9_vkQueueSubmit2(VkQueue, uint32_t cnt, const VkSubmitInfo2 *subs, VkFence fence) {
    VkResult ret = VK_SUCCESS;
    for (uint32_t i = 0; i < cnt; i++) {
        for (uint32_t j = 0; j < subs[i].commandBufferInfoCount; j++) {
            auto *cb = reinterpret_cast<V9CmdBuf *>(subs[i].pCommandBufferInfos[j].commandBuffer);
            if (cb && cb->last_err != VK_SUCCESS) {
                ret = cb->last_err;
                cb->last_err = VK_SUCCESS;
            }
        }
        // R3-P1-D8: only advance timeline semaphores and signal fence when submit succeeded.
        if (ret == VK_SUCCESS) {
            for (uint32_t j = 0; j < subs[i].signalSemaphoreInfoCount; j++) {
                auto *sem = reinterpret_cast<V9Sem *>(subs[i].pSignalSemaphoreInfos[j].semaphore);
                if (sem && sem->is_timeline) {
                    uint64_t nextVal = subs[i].pSignalSemaphoreInfos[j].value;
                    uint64_t curVal = __atomic_load_n(&sem->value, __ATOMIC_ACQUIRE);
                    while (nextVal > curVal && !__atomic_compare_exchange_n(&sem->value, &curVal, nextVal, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {}
                }
            }
        }
    }
    if (ret == VK_SUCCESS && fence) reinterpret_cast<V9Fence *>(fence)->signaled = true;
    return ret;
}

static VkResult VKAPI_CALL v9_vkCreateVideoSessionKHR(VkDevice dev, const VkVideoSessionCreateInfoKHR *info, const VkAllocationCallbacks *, VkVideoSessionKHR *out) {
    if (!dev || !info || !out || !info->pVideoProfile) return VK_ERROR_INITIALIZATION_FAILED;
    const auto op = info->pVideoProfile->videoCodecOperation;
    if (op != VK_VIDEO_CODEC_OPERATION_DECODE_AV1_BIT_KHR &&
        op != VK_VIDEO_CODEC_OPERATION_DECODE_VP9_BIT_KHR) {
        return VK_ERROR_VIDEO_PROFILE_OPERATION_NOT_SUPPORTED_KHR;
    }
    auto *d = reinterpret_cast<V9Device *>(dev);
    auto *vs = new V9VidSess{};
    vs->op = op;
    bool ten = info->pVideoProfile && info->pVideoProfile->lumaBitDepth == VK_VIDEO_COMPONENT_BIT_DEPTH_10_BIT_KHR;
    int rc = 0;
    if (vs->op == VK_VIDEO_CODEC_OPERATION_DECODE_VP9_BIT_KHR) {
        rc = v9_vp9_session_init(&vs->vp9, d->vcs, info->maxCodedExtent.width, info->maxCodedExtent.height, ten);
    } else {
        rc = v9_av1_session_init(&vs->av1, d->vcs, info->maxCodedExtent.width, info->maxCodedExtent.height, ten);
    }
    if (rc != 0) {
        delete vs;
        return VK_ERROR_OUT_OF_DEVICE_MEMORY;
    }
    pthread_mutex_lock(&d->sess_mtx);
    d->sessions.push_back(vs);
    pthread_mutex_unlock(&d->sess_mtx);
    *out = reinterpret_cast<VkVideoSessionKHR>(vs);
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroyVideoSessionKHR(VkDevice dev, VkVideoSessionKHR sess, const VkAllocationCallbacks *) {
    auto *vs = reinterpret_cast<V9VidSess *>(sess);
    if (!vs) return;
    if (dev) {
        auto *d = reinterpret_cast<V9Device *>(dev);
        pthread_mutex_lock(&d->sess_mtx);
        for (auto it = d->sessions.begin(); it != d->sessions.end(); ++it) {
            if (*it == vs) { d->sessions.erase(it); break; }
        }
        pthread_mutex_unlock(&d->sess_mtx);
    }
    if (vs->op == VK_VIDEO_CODEC_OPERATION_DECODE_VP9_BIT_KHR) {
        v9_vp9_session_destroy(&vs->vp9);
    } else {
        v9_av1_session_destroy(&vs->av1);
    }
    delete vs;
}
static VkResult VKAPI_CALL v9_vkGetVideoSessionMemoryRequirementsKHR(VkDevice, VkVideoSessionKHR, uint32_t *cnt, VkVideoSessionMemoryRequirementsKHR *reqs) {
    // Session memory is already allocated internally in V9Av1Session; report 0 bindings needed.
    (void)reqs;
    *cnt = 0;
    return VK_SUCCESS;
}
static VkResult VKAPI_CALL v9_vkBindVideoSessionMemoryKHR(VkDevice, VkVideoSessionKHR, uint32_t, const VkBindVideoSessionMemoryInfoKHR *) {
    return VK_SUCCESS;
}
static VkResult VKAPI_CALL v9_vkCreateVideoSessionParametersKHR(VkDevice, const VkVideoSessionParametersCreateInfoKHR *info, const VkAllocationCallbacks *, VkVideoSessionParametersKHR *out) {
    auto *vp = new V9VidParams{};
    for (const VkBaseInStructure *s = (const VkBaseInStructure *)info->pNext; s; s = s->pNext) {
        if (s->sType == VK_STRUCTURE_TYPE_VIDEO_DECODE_AV1_SESSION_PARAMETERS_CREATE_INFO_KHR) {
            auto *av1 = (const VkVideoDecodeAV1SessionParametersCreateInfoKHR *)s;
            if (av1->pStdSequenceHeader) {
                vp->seq_hdr = *av1->pStdSequenceHeader;
                if (av1->pStdSequenceHeader->pTimingInfo) {
                    vp->timing = *av1->pStdSequenceHeader->pTimingInfo;
                    vp->seq_hdr.pTimingInfo = &vp->timing;
                }
                if (av1->pStdSequenceHeader->pColorConfig) {
                    vp->color = *av1->pStdSequenceHeader->pColorConfig;
                    vp->seq_hdr.pColorConfig = &vp->color;
                }
                vp->has_seq = true;
            }
        }
    }
    *out = reinterpret_cast<VkVideoSessionParametersKHR>(vp);
    return VK_SUCCESS;
}
static void VKAPI_CALL v9_vkDestroyVideoSessionParametersKHR(VkDevice, VkVideoSessionParametersKHR p, const VkAllocationCallbacks *) {
    delete reinterpret_cast<V9VidParams *>(p);
}

static void VKAPI_CALL v9_vkCmdBeginVideoCodingKHR(VkCommandBuffer cb, const VkVideoBeginCodingInfoKHR *info) {
    auto *c = reinterpret_cast<V9CmdBuf *>(cb);
    c->cur_sess = reinterpret_cast<V9VidSess *>(info->videoSession);
    c->cur_params = reinterpret_cast<V9VidParams *>(info->videoSessionParameters);
}
static void VKAPI_CALL v9_vkCmdControlVideoCodingKHR(VkCommandBuffer, const VkVideoCodingControlInfoKHR *) {}
static void VKAPI_CALL v9_vkCmdEndVideoCodingKHR(VkCommandBuffer cb, const VkVideoEndCodingInfoKHR *) {
    auto *c = reinterpret_cast<V9CmdBuf *>(cb);
    c->cur_sess = nullptr;
    c->cur_params = nullptr;
}
static void VKAPI_CALL v9_vkCmdDecodeVideoKHR(VkCommandBuffer cb, const VkVideoDecodeInfoKHR *info) {
    auto *c = reinterpret_cast<V9CmdBuf *>(cb);
    if (!c || !c->cur_sess || !info) return;
    auto *src_buf = reinterpret_cast<V9BufObj *>(info->srcBuffer);
    if (!src_buf) { c->last_err = VK_ERROR_DEVICE_LOST; return; }
    V9Image *dst_img = resolve_image_view(info->dstPictureResource.imageViewBinding);
    if (!dst_img) { c->last_err = VK_ERROR_DEVICE_LOST; return; }
    V9Image *dpb_img = (info->pSetupReferenceSlot && info->pSetupReferenceSlot->pPictureResource)
        ? resolve_image_view(info->pSetupReferenceSlot->pPictureResource->imageViewBinding)
        : dst_img;
    int r = 0;
    if (c->cur_sess->op == VK_VIDEO_CODEC_OPERATION_DECODE_VP9_BIT_KHR) {
        r = v9_vp9_decode_video(&c->cur_sess->vp9, info,
                                &src_buf->b, dst_img, dpb_img, resolve_image_view);
    } else {
        if (!c->cur_params || !c->cur_params->has_seq) { c->last_err = VK_ERROR_INITIALIZATION_FAILED; return; }
        r = v9_av1_decode_video(&c->cur_sess->av1, info, &c->cur_params->seq_hdr,
                                &src_buf->b, dst_img, dpb_img, resolve_image_view);
    }
    if (r != 0) {
        fprintf(stderr, "v9_vkCmdDecodeVideoKHR failed: %d\n", r);
        c->last_err = VK_ERROR_DEVICE_LOST;
    }
}

static void VKAPI_CALL v9_vkCmdCopyImageToBuffer(VkCommandBuffer cb, VkImage srcImage, VkImageLayout, VkBuffer dstBuffer, uint32_t regionCount, const VkBufferImageCopy *regions) {
    auto *c = reinterpret_cast<V9CmdBuf *>(cb);
    auto *img_obj = reinterpret_cast<V9ImgObj *>(srcImage);
    auto *buf_obj = reinterpret_cast<V9BufObj *>(dstBuffer);
    if (!img_obj || !buf_obj || !img_obj->img.buf.cpu || !buf_obj->b.buf.cpu || (regionCount > 0 && !regions)) return;
    const V9Image &im = img_obj->img;
    uint32_t bpp = im.is_10bit ? 2u : 1u;
    uint64_t img_avail = (img_obj->mem_off <= im.buf.size) ? (im.buf.size - img_obj->mem_off) : 0ULL;
    uint64_t buf_avail = (buf_obj->mem_off <= buf_obj->b.buf.size) ? (buf_obj->b.buf.size - buf_obj->mem_off) : 0ULL;

    for (uint32_t i = 0; i < regionCount; i++) {
        const VkBufferImageCopy &rg = regions[i];
        if (rg.imageOffset.x != 0 || rg.imageOffset.y != 0) {
            if (c) c->last_err = VK_ERROR_FEATURE_NOT_PRESENT;
            continue;
        }
        bool is_plane1 = (rg.imageSubresource.aspectMask & VK_IMAGE_ASPECT_PLANE_1_BIT) != 0;
        uint32_t w = rg.imageExtent.width;
        uint32_t h = rg.imageExtent.height;
        uint32_t row_pixels = rg.bufferRowLength ? rg.bufferRowLength : w;
        uint32_t comp = is_plane1 ? 2u : 1u;
        uint64_t width_bytes = (uint64_t)w * comp * bpp;
        uint64_t dst_stride = (uint64_t)row_pixels * comp * bpp;
        if (w == 0 || h == 0 || width_bytes > dst_stride || width_bytes > im.pitch || width_bytes > UINT32_MAX || dst_stride > UINT32_MAX) {
            if (c) c->last_err = VK_ERROR_OUT_OF_DEVICE_MEMORY;
            continue;
        }
        uint64_t src_off = is_plane1 ? (uint64_t)im.uv_byte_off : 0ULL;
        uint64_t src_rows_aligned = (uint64_t)align_up(h, 32u);
        uint64_t src_need = src_rows_aligned * im.pitch;
        uint64_t dst_need = (uint64_t)(h - 1u) * dst_stride + width_bytes;
        uint64_t dst_off = rg.bufferOffset;
        if (src_off > img_avail || src_need > img_avail - src_off ||
            dst_off > buf_avail || dst_need > buf_avail - dst_off) {
            if (c) c->last_err = VK_ERROR_OUT_OF_DEVICE_MEMORY;
            continue;
        }
        const uint8_t *src = (const uint8_t *)im.buf.cpu + src_off;
        uint8_t *dst = (uint8_t *)buf_obj->b.buf.cpu + dst_off;
        v9_detile_y_plane(src, im.pitch, dst, (uint32_t)dst_stride, (uint32_t)width_bytes, h);
    }
}

// Stubs for optional queries FFmpeg may resolve
static void VKAPI_CALL v9_vkGetPhysicalDeviceExternalSemaphoreProperties(VkPhysicalDevice, const VkPhysicalDeviceExternalSemaphoreInfo *, VkExternalSemaphoreProperties *out) {
    out->exportFromImportedHandleTypes = 0;
    out->compatibleHandleTypes = 0;
    out->externalSemaphoreFeatures = 0;
}
static VkResult VKAPI_CALL v9_vkCreateSampler(VkDevice, const VkSamplerCreateInfo *, const VkAllocationCallbacks *, VkSampler *o) { *o = (VkSampler)0x1; return VK_SUCCESS; }
static void VKAPI_CALL v9_vkDestroySampler(VkDevice, VkSampler, const VkAllocationCallbacks *) {}
static VkResult VKAPI_CALL v9_vkCreateSamplerYcbcrConversion(VkDevice, const VkSamplerYcbcrConversionCreateInfo *, const VkAllocationCallbacks *, VkSamplerYcbcrConversion *o) { *o = (VkSamplerYcbcrConversion)0x1; return VK_SUCCESS; }
static void VKAPI_CALL v9_vkDestroySamplerYcbcrConversion(VkDevice, VkSamplerYcbcrConversion, const VkAllocationCallbacks *) {}
static VkResult VKAPI_CALL v9_vkEnumerateInstanceExtensionProperties(const char *, uint32_t *c, VkExtensionProperties *) { *c = 0; return VK_SUCCESS; }
static VkResult VKAPI_CALL v9_vkEnumerateInstanceLayerProperties(uint32_t *c, VkLayerProperties *) { *c = 0; return VK_SUCCESS; }

extern "C" {
__attribute__((visibility("default")))
PFN_vkVoidFunction VKAPI_CALL vkGetDeviceProcAddr(VkDevice, const char *name);

__attribute__((visibility("default")))
PFN_vkVoidFunction VKAPI_CALL vkGetInstanceProcAddr(VkInstance, const char *name) {
    if (!name) return nullptr;
#define RET(fn) if (!strcmp(name, #fn)) return (PFN_vkVoidFunction)v9_##fn
    if (!strcmp(name, "vkGetInstanceProcAddr")) return (PFN_vkVoidFunction)vkGetInstanceProcAddr;
    if (!strcmp(name, "vkGetDeviceProcAddr")) return (PFN_vkVoidFunction)vkGetDeviceProcAddr;
    RET(vkCreateInstance); RET(vkDestroyInstance);
    RET(vkEnumerateInstanceExtensionProperties); RET(vkEnumerateInstanceLayerProperties);
    RET(vkEnumeratePhysicalDevices);
    RET(vkGetPhysicalDeviceProperties); RET(vkGetPhysicalDeviceProperties2);
    RET(vkGetPhysicalDeviceFeatures2); RET(vkGetPhysicalDeviceMemoryProperties);
    RET(vkGetPhysicalDeviceQueueFamilyProperties); RET(vkGetPhysicalDeviceQueueFamilyProperties2);
    RET(vkEnumerateDeviceExtensionProperties);
    RET(vkGetPhysicalDeviceFormatProperties2); RET(vkGetPhysicalDeviceImageFormatProperties2);
    RET(vkGetPhysicalDeviceVideoCapabilitiesKHR); RET(vkGetPhysicalDeviceVideoFormatPropertiesKHR);
    RET(vkCreateDevice); RET(vkDestroyDevice); RET(vkGetDeviceQueue); RET(vkDeviceWaitIdle);
    RET(vkAllocateMemory); RET(vkFreeMemory); RET(vkMapMemory); RET(vkUnmapMemory);
    RET(vkGetMemoryHostPointerPropertiesEXT);
    RET(vkFlushMappedMemoryRanges); RET(vkInvalidateMappedMemoryRanges);
    RET(vkCreateBuffer); RET(vkDestroyBuffer); RET(vkGetBufferMemoryRequirements2);
    RET(vkBindBufferMemory); RET(vkGetBufferDeviceAddress);
    RET(vkCreateImage); RET(vkDestroyImage); RET(vkGetImageMemoryRequirements2);
    RET(vkBindImageMemory2); RET(vkGetImageSubresourceLayout);
    RET(vkCreateImageView); RET(vkDestroyImageView);
    RET(vkCreateSemaphore); RET(vkDestroySemaphore); RET(vkWaitSemaphores);
    RET(vkCreateFence); RET(vkDestroyFence); RET(vkResetFences); RET(vkWaitForFences); RET(vkGetFenceStatus);
    RET(vkCreateCommandPool); RET(vkDestroyCommandPool);
    RET(vkAllocateCommandBuffers); RET(vkFreeCommandBuffers);
    RET(vkBeginCommandBuffer); RET(vkEndCommandBuffer);
    RET(vkCmdPipelineBarrier); RET(vkCmdPipelineBarrier2);
    RET(vkQueueSubmit); RET(vkQueueSubmit2);
    RET(vkCreateVideoSessionKHR); RET(vkDestroyVideoSessionKHR);
    RET(vkGetVideoSessionMemoryRequirementsKHR); RET(vkBindVideoSessionMemoryKHR);
    RET(vkCreateVideoSessionParametersKHR); RET(vkDestroyVideoSessionParametersKHR);
    RET(vkCmdBeginVideoCodingKHR); RET(vkCmdControlVideoCodingKHR);
    RET(vkCmdEndVideoCodingKHR); RET(vkCmdDecodeVideoKHR);
    RET(vkCmdCopyImageToBuffer);
    RET(vkCreateSampler); RET(vkDestroySampler);
    RET(vkCreateSamplerYcbcrConversion); RET(vkDestroySamplerYcbcrConversion);
    RET(vkGetPhysicalDeviceExternalSemaphoreProperties);
#undef RET
    if (getenv("V9_VK_DEBUG")) fprintf(stderr, "[v9vk] unresolved: %s\n", name);
    return nullptr;
}

__attribute__((visibility("default")))
PFN_vkVoidFunction VKAPI_CALL vkGetDeviceProcAddr(VkDevice, const char *name) {
    return vkGetInstanceProcAddr(VK_NULL_HANDLE, name);
}
}
