#pragma once

#include <IOKit/IOReturn.h>
#include <stdint.h>

namespace elish::fairplay {

enum Selector : uint32_t {
    KeySeed=7, VerifyIdentity=8, ScopedSign=21, DeviceIdentity=22,
    HwInfo=23, DeviceType=26, CryptoRPC=40, Provisioning=100
};

struct IdentityBlob {
    uint32_t magic,version;
    uint8_t deviceID[32],publicKey[32],signature[32];
};

struct ScopedBlob {
    uint32_t magic,version,mode;
    uint8_t deviceID[32],scopeHash[32],requestHash[32],signature[32];
};

struct HwInfoBlob {
    uint32_t magic,kind;
    uint64_t value;
    uint32_t flags,reserved;
};

struct DeviceTypeBlob {
    uint32_t type;
    char model[12];
};

struct ProvisioningBlob {
    uint8_t header[32];
    IdentityBlob identity;
    uint32_t length;
    int32_t status;
};

static_assert(sizeof(IdentityBlob)==104);
static_assert(sizeof(ScopedBlob)==140);
static_assert(sizeof(HwInfoBlob)==24);
static_assert(sizeof(DeviceTypeBlob)==16);
static_assert(sizeof(ProvisioningBlob)==144);

struct Reply {
    uint8_t bytes[sizeof(ProvisioningBlob)];
    uint32_t size;
};

class Device {
public:
    bool initialize();
    IOReturn call(uint32_t selector,const uint8_t *input,uint32_t length,uint32_t capacity,Reply &reply);

private:
    uint8_t identityKey[32];
    IdentityBlob identity;
    uint32_t counters[21];
    bool verify(const uint8_t *input,uint32_t length) const;
    HwInfoBlob hardwareInfo(uint32_t kind) const;
};

}
