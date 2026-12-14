// MIT, Mossrail. Exact repair mask and diff, all pixels treated as four raw bytes.
#include <algorithm>
#include <cstddef>
#include <cstdint>
#include <thread>
#include <vector>
#if defined(__x86_64__) && defined(__GNUC__)
#include <immintrin.h>
#define MOSS_X86 1
#else
#define MOSS_X86 0
#endif
namespace {
void plain(const uint32_t* a,const uint32_t* b,const uint32_t* m,uint32_t* d,uint32_t* diff,size_t n) {
 for(size_t i=0;i<n;++i){const auto p=m[i]?b[i]:a[i];d[i]=p;diff[i]=p^a[i];}
}
#if MOSS_X86
__attribute__((target("avx2")))
void avx(const uint32_t* a,const uint32_t* b,const uint32_t* m,uint32_t* d,uint32_t* diff,size_t n) {
 size_t i=0;
 for(;i+8<=n;i+=8){
  const auto A=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(a+i));
  const auto B=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(b+i));
  const auto M=_mm256_loadu_si256(reinterpret_cast<const __m256i*>(m+i));
  const auto notSet=_mm256_cmpeq_epi32(M,_mm256_setzero_si256());
  const auto D=_mm256_blendv_epi8(B,A,notSet);
  _mm256_storeu_si256(reinterpret_cast<__m256i*>(d+i),D);
  _mm256_storeu_si256(reinterpret_cast<__m256i*>(diff+i),_mm256_xor_si256(D,A));
 }
 plain(a+i,b+i,m+i,d+i,diff+i,n-i);
}
#endif
}
extern "C" int moss_repair_rgba(const uint32_t* a,const uint32_t* b,const uint32_t* mask,uint32_t* out,
                               uint32_t* diff,size_t n,unsigned workers,bool scalar_only) {
 if(!a||!b||!mask||!out||!diff||n>16777216||workers<1||workers>16)return -1;
 bool simd=false;
#if MOSS_X86
 simd=!scalar_only&&__builtin_cpu_supports("avx2");
#endif
 auto work=[&](size_t off,size_t end){
#if MOSS_X86
  if(simd){avx(a+off,b+off,mask+off,out+off,diff+off,end-off);return;}
#endif
  plain(a+off,b+off,mask+off,out+off,diff+off,end-off);
 };
 if(n<8192||workers==1)work(0,n);
 else{
   std::vector<std::jthread> jobs;
   for(unsigned k=1;k<workers;++k)jobs.emplace_back(work,n*k/workers,n*(k+1)/workers);
   work(0,n/workers);
 }
 return simd?2:1;
}
