#include "../ElishFairPlayProtocol.h"
#include <array>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

using namespace elish::fairplay;
using Bytes=std::vector<uint8_t>;

static Device device;
static unsigned checks;

static Bytes check(uint32_t selector,const Bytes &input,uint32_t capacity,IOReturn expected,uint32_t size)
{
    Reply reply;
    memset(&reply,0xa5,sizeof(reply));
    const IOReturn status=device.call(selector,input.data(),input.size(),capacity,reply);
    assert(status==expected&&reply.size==size&&size<=capacity);
    for(size_t i=size;i<sizeof(reply.bytes);++i)assert(reply.bytes[i]==0xa5);
    ++checks;
    return Bytes(reply.bytes,reply.bytes+size);
}

static std::string hex(const Bytes &data)
{
    std::string result;
    for(uint8_t byte:data){
        char text[3];
        snprintf(text,sizeof(text),"%02x",byte);
        result+=text;
    }
    return result;
}

static void testQueries()
{
    constexpr uint32_t sizes[]={104,24,16,144};
    constexpr uint32_t selectors[]={22,23,26,100};
    for(unsigned i=0;i<4;++i){
        for(uint32_t cap=0;cap<=145;++cap){
            if(cap<4){
                check(selectors[i],{},cap,kIOReturnNoSpace,0);
                continue;
            }
            if(cap<sizes[i]){
                const Bytes word=(i==0||i==3)?Bytes{0,0,0,1}:Bytes{1,0,0,0};
                assert(check(selectors[i],{},cap,0,4)==word);
            }else check(selectors[i],{},cap,0,sizes[i]);
        }
    }
    assert(hex(check(26,{},16,0,16))=="0100000069506164372c310000000000");
    assert(hex(check(23,{},24,0,24))=="4f4857310100000001000000000000000200000000000000");
    for(const auto &invalid:std::array<Bytes,6>{{{0},{1,0,0},{0,0,0,0},{21,0,0,0},{0xff,0xff,0xff,0xff},{1,0,0,0,0}}})
        check(23,invalid,24,kIOReturnBadArgument,0);
    check(23,{0},3,kIOReturnNoSpace,0);
    for(uint32_t selector=0;selector<=5;++selector)check(selector,{1,2,3},144,0,0);
    for(uint32_t selector:{6u,40u,101u,UINT32_MAX})check(selector,{1},144,kIOReturnUnsupported,0);
}

static void testVectors()
{
    assert(hex(check(7,{},32,0,32))=="e672efbf667d0db46a6dfad3416d84e35b40eaeeb7e169697d856a481f2649e2");
    assert(hex(check(7,Bytes(64),32,0,32))=="a410072a871ddb945ed79a5416891d0717a965913b6eaf3c37c33b876271c245");
    check(7,Bytes(65),32,kIOReturnBadArgument,0);
    check(7,Bytes(65),31,kIOReturnNoSpace,0);
    check(7,{},31,kIOReturnNoSpace,0);
    const Bytes identity=check(22,{},104,0,104);
    assert(hex(identity)==
        "4f465031010000000a6cbe05cd924f2cbc8e3e672c9abe498fec490dcd1f50fb"
        "5251ff0d45258387f7749e1513af4570c2ad0aa8b29ff00a4045bd93c41f81f5"
        "e80318a25b48fec01967ebd96dfeefb21959c08e0e5289092a1743337acec60c"
        "16728ca9bcb7c4f0");
    const std::string scope="com.apple.appstore/sign",request="request-bytes";
    Bytes input={0,static_cast<uint8_t>(scope.size())};
    input.insert(input.end(),scope.begin(),scope.end());
    input.insert(input.end(),request.begin(),request.end());
    const Bytes signedRequest=check(21,input,140,0,140);
    assert(hex(signedRequest)==
        "4f46533101000000000000000a6cbe05cd924f2cbc8e3e672c9abe498fec490d"
        "cd1f50fb5251ff0d4525838739581f5d109f94712045e221e241fb4ee49211a2"
        "1b2d4537d5c043a85bd010bfc354812e610d66764fd5f930493349476523ea9a"
        "517ceb09a14c6faaca20ff999f1f086550c483103cedcf3a6a5bc9c308e92e2d"
        "258d73527b403b520fa71ba6");
    for(auto blob:{identity,signedRequest}){
        check(8,blob,0,0,0);
        for(auto &byte:blob){
            byte^=1;
            check(8,blob,144,kIOReturnUnsupported,0);
            byte^=1;
        }
        blob.pop_back();
        check(8,blob,0,kIOReturnUnsupported,0);
    }
    check(8,{},0,kIOReturnUnsupported,0);
    check(21,{},140,kIOReturnUnsupported,0);
    check(21,{1},140,kIOReturnUnsupported,0);
    check(21,{2,0},140,kIOReturnUnsupported,0);
    check(21,{0,65},140,kIOReturnBadArgument,0);
    check(21,{0,1},139,kIOReturnBadArgument,0);
    check(21,input,139,kIOReturnNoSpace,0);
    Bytes fullScope(66,0);
    fullScope[0]=1;
    fullScope[1]=64;
    const Bytes empty=check(21,fullScope,140,0,140);
    assert(empty[8]==1&&Bytes(empty.begin()+76,empty.begin()+108)==Bytes(32));
    check(8,empty,0,0,0);
    for(size_t count:{0,1,31,32,33,4097}){
        Bytes header(count,0xab);
        const Bytes frame=check(100,header,144,0,144);
        header.resize(32);
        header.insert(header.end(),identity.begin(),identity.end());
        header.insert(header.end(),{104,0,0,0,0,0,0,0});
        assert(frame==header);
    }
}

static void testCounters()
{
    assert(device.initialize());
    std::array<std::thread,8> workers;
    for(auto &worker:workers)worker=std::thread([]{
        for(int i=0;i<1000;++i){
            Reply reply;
            assert(device.call(22,nullptr,0,104,reply)==0&&reply.size==104);
            assert(device.call(8,reply.bytes,104,0,reply)==0&&reply.size==0);
        }
    });
    for(auto &worker:workers)worker.join();
    check(7,{},32,0,32);
    check(21,{0,0},140,0,140);
    check(26,{},16,0,16);
    check(100,{},144,0,144);
    constexpr uint64_t expected[]={0,1,1,3,64,104,140,3,3,1,16014,8000,1,8000,1,1,16,0,1,0,1};
    for(uint8_t kind=1;kind<=20;++kind){
        const Bytes result=check(23,{kind,0,0,0},24,0,24);
        HwInfoBlob info;
        memcpy(&info,result.data(),sizeof(info));
        assert(info.magic==0x3157484f&&info.kind==kind&&info.value==expected[kind]);
        assert(info.flags==(kind==1?2u:0u)&&info.reserved==0);
    }
    assert(check(23,{11,0,0,0},4,0,4)==Bytes({0x40,0x1f,0,0}));
}

int main()
{
    assert(device.initialize());
    testQueries();
    testVectors();
    testCounters();
    printf("PASS RFC4231 SHA256/HMAC, selectors 0-5/7/8/21/22/23/26/40/100, kinds 1-20, %u calls + 16000 concurrent calls\n",checks);
}
