#include "fairplay.h"
#include "../ElishFairPlayProtocol.h"
#include <cassert>
#include <cstdio>
#include <cstring>
#include <random>

using Bytes=std::vector<uint8_t>;
int main()
{
    elish::fairplay::Device device;
    assert(device.initialize()&&idroid::fairplay::init("iPad7,1"));
    std::mt19937 random(2294);
    unsigned calls=0;
    auto compare=[&](uint32_t selector,const Bytes &input,uint32_t capacity){
        uint32_t length=capacity;
        Bytes expected;
        const auto result=idroid::fairplay::call(selector,input,&length,&expected);
        elish::fairplay::Reply output={};
        auto code=device.call(selector,input.data(),input.size(),capacity,output);
        assert(uint32_t(code)==result);
        assert(output.size==expected.size()&&output.size<=capacity);
        if(!result)assert(output.size==length);
        if(output.size)assert(!memcmp(output.bytes,expected.data(),output.size));
        ++calls;
        return expected;
    };
    for(uint32_t selector:{0,1,2,3,4,5,6,7,8,21,22,23,26,40,100,101}){
        for(uint32_t cap=0;cap<=145;++cap){
            for(int n:{0,1,2,4,31,32,63,64,65,66,104,140,145,4096,8193}){
                Bytes input(n);
                for(auto &v:input)v=uint8_t(random());
                if(selector==21&&n>=2){
                    input[0]=random()%3;
                    input[1]=random()%66;
                }
                auto output=compare(selector,input,cap);
                if(output.size()==104||output.size()==140){
                    compare(8,output,0);
                    output[random()%output.size()]^=1;
                    compare(8,output,0);
                }
            }
        }
    }
    for(uint8_t kind=0;kind<=21;++kind){
        for(uint32_t cap=0;cap<=25;++cap)compare(23,{kind,0,0,0},cap);
    }
    printf("PASS %u calls with identical results against tiann/iDroid PR 2294\n",calls);
}
