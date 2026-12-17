#include <IOKit/IODeviceTreeSupport.h>
#include <IOKit/IOLib.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/IOService.h>
#include <IOKit/IOUserClient.h>
#include <libkern/c++/OSData.h>
#include "ElishFairPlayProtocol.h"

extern "C" void elish_fairplay_start(void);
extern "C" void proc_selfname(char *,int);

class FairPlayIOKit: public IOService {
    OSDeclareDefaultStructors(FairPlayIOKit)
};

class com_apple_driver_FairPlayIOKit final: public FairPlayIOKit {
    OSDeclareDefaultStructors(com_apple_driver_FairPlayIOKit)
};

class AvpFairPlayDriver final: public FairPlayIOKit {
    OSDeclareDefaultStructors(AvpFairPlayDriver)
};

class com_apple_driver_FairPlayIOKitUserClient: public IOUserClient {
    OSDeclareDefaultStructors(com_apple_driver_FairPlayIOKitUserClient)
public:
    IOService *getService() override {return getProvider();}
    IOReturn clientClose() override;
    IOReturn externalMethod(uint32_t,IOExternalMethodArguments *,IOExternalMethodDispatch *,OSObject *,void *) override;
};

class AvpFairPlayUserClient final: public com_apple_driver_FairPlayIOKitUserClient {
    OSDeclareDefaultStructors(AvpFairPlayUserClient)
};

OSDefineMetaClassAndStructors(FairPlayIOKit,IOService)
OSDefineMetaClassAndStructors(com_apple_driver_FairPlayIOKit,FairPlayIOKit)
OSDefineMetaClassAndStructors(AvpFairPlayDriver,FairPlayIOKit)
OSDefineMetaClassAndStructors(com_apple_driver_FairPlayIOKitUserClient,IOUserClient)
OSDefineMetaClassAndStructors(AvpFairPlayUserClient,com_apple_driver_FairPlayIOKitUserClient)

namespace {
using namespace elish::fairplay;

Device device;
uint32_t logged[102];

bool prepareProduct()
{
    auto product=OSSharedPtr<IORegistryEntry>(IORegistryEntry::fromPath("/product",gIODTPlane),OSNoRetain);
    if(!product){
        auto root=OSSharedPtr<IORegistryEntry>(IORegistryEntry::fromPath("/",gIODTPlane),OSNoRetain);
        product.reset(OSTypeAlloc(IORegistryEntry),OSNoRetain);
        if(!root||!product||!product->init())return false;
        product->setName("product",gIODTPlane);
        if(!product->attachToParent(root.get(),gIODTPlane))return false;
    }
    uint32_t version=2;
    return product->setProperty("udid-version",&version,sizeof(version));
}

template<class Service,class Client>
bool publish(IOService *provider)
{
    auto service=OSSharedPtr<Service>(OSTypeAlloc(Service),OSNoRetain);
    if(!service||!service->init())return false;
    const char *name=service->getMetaClass()->getClassName();
    service->setName(name);
    if(!service->setProperty("IOClass",name)||
       !service->setProperty("IOProviderClass","IOResources")||
       !service->setProperty("IOUserClientClass",Client::metaClass->getClassName())||
       !service->setProperty("IOMatchCategory","FairPlayIOKit")||
       !service->setProperty("CFBundleIdentifier","com.apple.driver.FairPlayIOKit")||
       !service->attach(provider))return false;
    if(!service->start(provider)){
        service->detach(provider);
        return false;
    }
    service->registerService(kIOServiceSynchronous);
    printf("[elish-fairplay] registered %s client=%s\n",name,Client::metaClass->getClassName());
    return true;
}

IOReturn invoke(uint32_t selector,IOExternalMethodArguments &args,uint32_t capacity,Reply &reply)
{
    auto *descriptor=args.structureInputDescriptor;
    if(!descriptor){
        return device.call(selector,static_cast<const uint8_t *>(args.structureInput),args.structureInputSize,capacity,reply);
    }
    if(args.structureInputSize||!descriptor->getLength())return kIOReturnBadArgument;
    if(descriptor->getLength()>1024*1024)return kIOReturnMessageTooLarge;
    const auto size=static_cast<uint32_t>(descriptor->getLength());
    auto *bytes=static_cast<uint8_t *>(IOMallocData(size));
    if(!bytes)return kIOReturnNoMemory;
    IOReturn status=descriptor->prepare();
    if(status==kIOReturnSuccess){
        const auto count=descriptor->readBytes(0,bytes,size);
        status=descriptor->complete();
        if(count!=size)status=kIOReturnUnderrun;
        if(status==kIOReturnSuccess)status=device.call(selector,bytes,size,capacity,reply);
    }
    IOFreeData(bytes,size);
    return status;
}

IOReturn deliver(IOExternalMethodArguments &args,const Reply &reply)
{
    if(args.structureVariableOutputData){
        auto *data=OSData::withBytes(reply.bytes,reply.size);
        if(!data)return kIOReturnNoMemory;
        *args.structureVariableOutputData=data;
    }else if(reply.size){
        if(auto *out=args.structureOutputDescriptor){
            IOReturn status=out->prepare();
            if(status!=kIOReturnSuccess)return status;
            const auto written=out->writeBytes(0,reply.bytes,reply.size);
            status=out->complete();
            if(status!=kIOReturnSuccess)return status;
            if(written!=reply.size)return kIOReturnUnderrun;
            args.structureOutputDescriptorSize=reply.size;
        }else{
            if(!args.structureOutput)return kIOReturnBadArgument;
            memcpy(args.structureOutput,reply.bytes,reply.size);
            args.structureOutputSize=reply.size;
        }
    }
    return kIOReturnSuccess;
}
}

IOReturn com_apple_driver_FairPlayIOKitUserClient::clientClose()
{
    if(!isInactive())terminate();
    return kIOReturnSuccess;
}

IOReturn com_apple_driver_FairPlayIOKitUserClient::externalMethod(uint32_t selector,IOExternalMethodArguments *args,
    IOExternalMethodDispatch *,OSObject *,void *)
{
    if(!args)return kIOReturnBadArgument;
    elish::fairplay::Reply reply={};
    uint32_t capacity=args->structureOutputSize;
    if(args->structureVariableOutputData)capacity=sizeof(reply.bytes);
    else if(args->structureOutputDescriptor)capacity=args->structureOutputDescriptorSize;
    args->structureOutputSize=0;
    args->structureOutputDescriptorSize=0;
    args->scalarOutputCount=0;
    if(isInactive())return kIOReturnOffline;
    if(args->structureOutputDescriptor&&capacity>args->structureOutputDescriptor->getLength())return kIOReturnBadArgument;
    IOReturn status=invoke(selector,*args,capacity,reply);
    if(status==kIOReturnSuccess)status=deliver(*args,reply);
    const auto slot=selector<=100?selector:101;
    if(__atomic_fetch_add(&logged[slot],1,__ATOMIC_RELAXED)<8){
        char name[32]={};
        proc_selfname(name,sizeof(name));
        const auto length=args->structureInputDescriptor?args->structureInputDescriptor->getLength():args->structureInputSize;
        printf("[elish-fairplay] %s sel=%u in=%llu scalar=%u cap=%u out=%u rc=0x%x\n",name,selector,
               static_cast<unsigned long long>(length),args->scalarInputCount,capacity,reply.size,static_cast<uint32_t>(status));
    }
    return status;
}

extern "C" void elish_fairplay_start(void)
{
    IOService *provider=IOService::getResourceService();
    if(!provider||!device.initialize()||!prepareProduct()){
        printf("[elish-fairplay] initialization failed\n");
        return;
    }
    const bool primary=publish<com_apple_driver_FairPlayIOKit,com_apple_driver_FairPlayIOKitUserClient>(provider);
    const bool avp=publish<AvpFairPlayDriver,AvpFairPlayUserClient>(provider);
    printf("[elish-fairplay] primary=%u avp=%u udid-version=2\n",primary,avp);
}
