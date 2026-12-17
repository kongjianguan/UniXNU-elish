#include "ElishFairPlayProtocol.h"
#include <string.h>

#ifdef KERNEL
extern "C" {
#include <corecrypto/cchmac.h>
#include <libkern/crypto/sha2.h>
}
#else
#include <CommonCrypto/CommonDigest.h>
#include <CommonCrypto/CommonHMAC.h>
#endif

namespace elish::fairplay {
namespace {

constexpr uint32_t identityMagic=0x3150464f,scopedMagic=0x3153464f,hardwareMagic=0x3157484f;
constexpr uint32_t version=1,maxLabel=64;
constexpr DeviceTypeBlob deviceType={1,"iPad7,1"};
constexpr char softwareRoot[]="iDroid FairPlay: software-bridge";
static_assert(sizeof(softwareRoot)-1==32);

enum Counter : uint32_t {
    Calls=10,Identities=11,Seeds=12,Verifications=13,Types=14,Scopes=15,Queries=16,Frames=20
};

void sha256(const void *data,uint32_t length,uint8_t *out)
{
#ifdef KERNEL
    SHA256_CTX context;
    SHA256_Init(&context);
    SHA256_Update(&context,data,length);
    SHA256_Final(out,&context);
#else
    CC_SHA256(data,length,out);
#endif
}

void hmac(const void *key,uint32_t keySize,const void *data,uint32_t length,uint8_t *out)
{
#ifdef KERNEL
    cchmac(ccsha256_di(),keySize,key,length,data,out);
#else
    CCHmac(kCCHmacAlgSHA256,key,keySize,data,length,out);
#endif
}

bool equalDigest(const uint8_t *a,const uint8_t *b)
{
#ifdef KERNEL
    return cc_cmp_safe(32,a,b)==0;
#else
    return timingsafe_bcmp(a,b,32)==0;
#endif
}

void derive(uint8_t slot,const void *label,uint32_t length,uint8_t *out)
{
    uint8_t message[1+maxLabel]={slot};
    memcpy(message+1,label,length);
    hmac(softwareRoot,sizeof(softwareRoot)-1,message,1+length,out);
}

template<typename T>
IOReturn emit(Reply &reply,const T &value)
{
    static_assert(sizeof(value)<=sizeof(reply.bytes));
    memcpy(reply.bytes,&value,sizeof(value));
    reply.size=sizeof(value);
    return kIOReturnSuccess;
}

uint32_t readWord(const uint8_t *bytes)
{
    uint32_t value;
    memcpy(&value,bytes,sizeof(value));
    return value;
}

}

bool Device::initialize()
{
    constexpr uint8_t expected[32]={
        0xb0,0x34,0x4c,0x61,0xd8,0xdb,0x38,0x53,0x5c,0xa8,0xaf,0xce,0xaf,0x0b,0xf1,0x2b,
        0x88,0x1d,0xc2,0x00,0xc9,0x83,0x3d,0xa7,0x26,0xe9,0x37,0x6c,0x2e,0x32,0xcf,0xf7
    };
    uint8_t key[20],digest[32];
    memset(key,0x0b,sizeof(key));
    hmac(key,sizeof(key),"Hi There",8,digest);
    if(!equalDigest(digest,expected))return false;
    memset(counters,0,sizeof(counters));
    derive(0,"identity",8,identityKey);
    identity.magic=identityMagic;
    identity.version=version;
    derive(1,"device-id",9,identity.deviceID);
    derive(1,"pub-half",8,identity.publicKey);
    hmac(identityKey,sizeof(identityKey),&identity,sizeof(identity)-32,identity.signature);
    return verify(reinterpret_cast<const uint8_t *>(&identity),sizeof(identity));
}

bool Device::verify(const uint8_t *input,uint32_t length) const
{
    if(length==sizeof(IdentityBlob)){
        if(readWord(input)!=identityMagic)return false;
    }else if(length==sizeof(ScopedBlob)){
        if(readWord(input)!=scopedMagic||readWord(input+8)>1)return false;
    }else return false;
    if(readWord(input+4)!=version)return false;
    uint8_t expected[32];
    hmac(identityKey,sizeof(identityKey),input,length-32,expected);
    return equalDigest(expected,input+length-32);
}

HwInfoBlob Device::hardwareInfo(uint32_t kind) const
{
    HwInfoBlob info={hardwareMagic,kind,0,0,0};
    switch(kind){
        case 1: info.flags=2;info.value=deviceType.type;break;
        case 2: info.value=deviceType.type;break;
        case 3: case 7: case 8: info.value=3;break;
        case 4: info.value=maxLabel;break;
        case 5: info.value=sizeof(IdentityBlob);break;
        case 6: info.value=sizeof(ScopedBlob);break;
        case 9: case 18: info.value=1;break;
        case 17: case 19: break;
        default: info.value=__atomic_load_n(&counters[kind],__ATOMIC_RELAXED);break;
    }
    return info;
}

IOReturn Device::call(uint32_t selector,const uint8_t *input,uint32_t length,uint32_t capacity,Reply &reply)
{
    reply.size=0;
    __atomic_fetch_add(&counters[Calls],1,__ATOMIC_RELAXED);
    if(length&&!input)return kIOReturnBadArgument;
    if(selector<=5)return kIOReturnSuccess;
    switch(selector){
        case KeySeed:{
            if(capacity<32)return kIOReturnNoSpace;
            if(length>maxLabel)return kIOReturnBadArgument;
            if(length)derive(2,input,length,reply.bytes);
            else derive(2,"keyseed",7,reply.bytes);
            reply.size=32;
            __atomic_fetch_add(&counters[Seeds],1,__ATOMIC_RELAXED);
            return kIOReturnSuccess;
        }
        case VerifyIdentity:
            __atomic_fetch_add(&counters[Verifications],1,__ATOMIC_RELAXED);
            return verify(input,length)?kIOReturnSuccess:kIOReturnUnsupported;
        case ScopedSign:{
            if(length<2||input[0]>1)return kIOReturnUnsupported;
            const uint32_t scopeLength=input[1];
            if(scopeLength>maxLabel||length<2+scopeLength)return kIOReturnBadArgument;
            if(capacity<sizeof(ScopedBlob))return kIOReturnNoSpace;
            ScopedBlob blob={};
            blob.magic=scopedMagic;
            blob.version=version;
            blob.mode=input[0];
            memcpy(blob.deviceID,identity.deviceID,sizeof(blob.deviceID));
            uint8_t scope[5+maxLabel]={'s','c','o','p','e'};
            memcpy(scope+5,input+2,scopeLength);
            sha256(scope,5+scopeLength,blob.scopeHash);
            const uint32_t start=2+scopeLength;
            if(length>start)sha256(input+start,length-start,blob.requestHash);
            hmac(identityKey,sizeof(identityKey),&blob,sizeof(blob)-32,blob.signature);
            __atomic_fetch_add(&counters[Scopes],1,__ATOMIC_RELAXED);
            return emit(reply,blob);
        }
        case DeviceIdentity:
            if(capacity<4)return kIOReturnNoSpace;
            __atomic_fetch_add(&counters[Identities],1,__ATOMIC_RELAXED);
            if(capacity<sizeof(identity))return emit(reply,version<<24);
            return emit(reply,identity);
        case HwInfo:{
            if(capacity<4)return kIOReturnNoSpace;
            if(length&&length!=4)return kIOReturnBadArgument;
            const uint32_t kind=length?readWord(input):1;
            if(!kind||kind>20)return kIOReturnBadArgument;
            __atomic_fetch_add(&counters[Queries],1,__ATOMIC_RELAXED);
            const HwInfoBlob info=hardwareInfo(kind);
            if(capacity<sizeof(info))return emit(reply,static_cast<uint32_t>(info.value));
            return emit(reply,info);
        }
        case DeviceType:
            if(capacity<4)return kIOReturnNoSpace;
            __atomic_fetch_add(&counters[Types],1,__ATOMIC_RELAXED);
            if(capacity<sizeof(deviceType))return emit(reply,deviceType.type);
            return emit(reply,deviceType);
        case Provisioning:{
            if(capacity<4)return kIOReturnNoSpace;
            __atomic_fetch_add(&counters[Frames],1,__ATOMIC_RELAXED);
            if(capacity<sizeof(ProvisioningBlob))return emit(reply,version<<24);
            ProvisioningBlob frame={};
            if(length)memcpy(frame.header,input,length<sizeof(frame.header)?length:sizeof(frame.header));
            frame.identity=identity;
            frame.length=sizeof(identity);
            return emit(reply,frame);
        }
        case CryptoRPC:
        default:
            return kIOReturnUnsupported;
    }
}

}
