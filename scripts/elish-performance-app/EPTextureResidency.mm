#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <atomic>
#include <cstring>
#include <time.h>
#include <unistd.h>
#include <os/proc.h>

namespace {
constexpr NSUInteger side = 2048;
constexpr NSUInteger row = side * 4;
constexpr NSUInteger bytes = row * side;
constexpr NSUInteger count = 36;

bool copyTexture(id<MTLCommandQueue> queue, id<MTLBuffer> buffer, id<MTLTexture> texture, bool upload)
{
    id<MTLCommandBuffer> commands = [queue commandBuffer];
    id<MTLBlitCommandEncoder> blit = [commands blitCommandEncoder];
    if (!blit) return false;
    MTLOrigin origin = MTLOriginMake(0, 0, 0);
    MTLSize size = MTLSizeMake(side, side, 1);
    if (upload) {
        [blit copyFromBuffer:buffer sourceOffset:0 sourceBytesPerRow:row sourceBytesPerImage:bytes
                  sourceSize:size toTexture:texture destinationSlice:0 destinationLevel:0 destinationOrigin:origin];
    } else {
        [blit copyFromTexture:texture sourceSlice:0 sourceLevel:0 sourceOrigin:origin sourceSize:size
                     toBuffer:buffer destinationOffset:0 destinationBytesPerRow:row destinationBytesPerImage:bytes];
    }
    [blit endEncoding];
    [commands commit];
    [commands waitUntilCompleted];
    return commands.status == MTLCommandBufferStatusCompleted;
}

void pattern(uint8_t *pixels, NSUInteger index)
{
    for (NSUInteger y = 0; y < side; ++y) {
        for (NSUInteger x = 0; x < side; ++x) {
            pixels[0] = (uint8_t)(index * 7 + y);
            pixels[1] = (uint8_t)(index + x);
            pixels[2] = (uint8_t)((x >> 3) ^ (y >> 3));
            pixels[3] = (uint8_t)(index * 3 + x + y);
            pixels += 4;
        }
    }
}
}

extern "C" NSDictionary *elishTextureResidency()
{
    static std::atomic_flag active = ATOMIC_FLAG_INIT;
    if (active.test_and_set()) return @{@"error":@"busy"};
    struct Guard { ~Guard() { active.clear(); } } guard;
    id<MTLDevice> device = MTLCreateSystemDefaultDevice();
    id<MTLCommandQueue> queue = [device newCommandQueue];
    id<MTLBuffer> staging = [device newBufferWithLength:bytes options:MTLResourceStorageModeShared];
    NSMutableData *expected = [NSMutableData dataWithLength:bytes];
    if (!queue || !staging.contents || !expected.mutableBytes) return @{@"error":@"initialization"};
    MTLTextureDescriptor *desc = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatRGBA8Unorm
                                                                                  width:side height:side mipmapped:NO];
    desc.storageMode = MTLStorageModePrivate;
    desc.usage = MTLTextureUsageShaderRead;
    NSMutableArray<id<MTLTexture>> *textures = [NSMutableArray arrayWithCapacity:count];
    NSMutableArray<NSNumber *> *allocation = [NSMutableArray arrayWithCapacity:count];
    uint64_t start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    for (NSUInteger i = 0; i < count; ++i) @autoreleasepool {
        size_t available = os_proc_available_memory();
        if (available && available < bytes * 4) return @{@"error":@"pressure", @"index":@(i)};
        uint64_t begin = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
        id<MTLTexture> texture = [device newTextureWithDescriptor:desc];
        [allocation addObject:@((clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - begin) / 1000)];
        if (!texture) return @{@"error":@"allocation", @"index":@(i), @"alloc_us":allocation};
        [textures addObject:texture];
        pattern(static_cast<uint8_t *>(staging.contents), i);
        if (!copyTexture(queue, staging, texture, true)) return @{@"error":@"upload", @"index":@(i)};
    }
    for (NSUInteger i = count; i > 0; --i) @autoreleasepool {
        memset(staging.contents, 0, bytes);
        pattern(static_cast<uint8_t *>(expected.mutableBytes), i - 1);
        if (!copyTexture(queue, staging, textures[i - 1], false)) return @{@"error":@"readback", @"index":@(i - 1)};
        if (memcmp(staging.contents, expected.bytes, bytes)) return @{@"error":@"pixels", @"index":@(i - 1)};
    }
    return @{@"test":@"texture-residency", @"pid":@(getpid()), @"textures":@(count),
             @"checked_bytes":@(count * bytes), @"alloc_us":allocation,
             @"elapsed_us":@((clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start) / 1000)};
}
