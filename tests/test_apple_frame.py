from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import apple_frame


class FramePolicy(unittest.TestCase):
    def test_require_pinned_code(self):
        for fn in (apple_frame.system, apple_frame.renderer, apple_frame.cache):
            with self.assertRaises(ValueError):
                fn("missing source")

    def test_native_decisions(self):
        compiler = shutil.which("cl") or shutil.which("clang++") or shutil.which("g++")
        if not compiler:
            self.skipTest("C++17 compiler required")
        code = r"""
#include "PrototypeFramePolicy.h"
#include <cassert>
using namespace px_frame;
int main() {
  ThermalPacing pacing;
  assert(pacing.update(1,0,60)==1);
  assert(pacing.update(1,2,60)==2);
  assert(pacing.update(1,3,60)==3);
  assert(pacing.update(4,3,60)==4);
  for(unsigned i=0;i<179;++i) assert(pacing.update(1,0,60)==3);
  assert(pacing.update(1,0,60)==1);
  assert(pacing.update(1,2,120)==4);
  assert(pacing.update(1,2,50)==2);
  for(unsigned n=0;n<=512;++n) {
    assert(split(n,128,false,true,true,true)==(n>=128));
    assert(split(n,128,true,false,true,false)==(n>=128));
    assert(split(n,128,true,true,false,true)==(n>=256));
    assert(split(n,128,true,true,true,false)==(n>=256));
    assert(split(n,128,true,true,false,false)==(n>=128));
  }
  struct Draw { int set_shared, set_constants, texture_sets[2]; } draw{10,11,{12,13}};
  for (unsigned mask=0;mask<16;mask++) {
    unsigned used=0, calls=0;
    bind_sets(mask, draw, [&](unsigned first,unsigned count,const int* sets,bool constants) {
      assert(first+count<=4 && count);
      assert(constants==(first<=1 && first+count>1));
      ++calls;
      for(unsigned j=0;j<count;j++) {
        assert(sets[j]==int(10+first+j));
        assert(!(used & (1u<<(first+j))));
        used |= 1u << (first+j);
      }
    });
    unsigned runs=0;
    for (unsigned i=0;i<4;i++)
      runs += (mask & (1u<<i)) && (!i || !(mask & (1u<<(i-1))));
    assert(used==mask && calls==runs);
  }
  DepthRepeat depth;
  assert(!depth.discard(true,true,6,false));
  assert(depth.discard(true,false,6,false));
  assert(!depth.discard(true,false,6,true));
  assert(!depth.discard(true,false,9,true));
  assert(!depth.discard(false,false,9,true));
  assert(!depth.discard(true,false,9,true));
  assert(!depth.discard(true,true,9,true));
  assert(depth.discard(true,false,9,true));
  depth={};
  assert(!depth.discard(true,false,9,true));
  for (unsigned flags=0;flags<128;++flags) {
    bool exact = identity_copy(!(flags&1), flags&2?2:1, flags&4?2:1,
                               flags&8?2.0f:1.0f, flags&16?2:0,
                               !(flags&32), !(flags&64));
    assert(exact==(flags==0));
  }
  assert(identity_copy(true,1,1,1.0f,1,true,true));
  uint8_t bytes[64] = {32,0,0,0,1,0,0,0,3,0,0,0,4,0,0,0,42};
  uint8_t uuid[16] = {42};
  assert(compatible(bytes,64,3,4,uuid));
  for (size_t i=0;i<32;++i) {
    assert(!compatible(bytes,i,3,4,uuid));
    bytes[i]^=1;
    assert(!compatible(bytes,64,3,4,uuid));
    bytes[i]^=1;
  }
  assert(!compatible(bytes,(128u<<20)+1,3,4,uuid));
  assert(!compatible(nullptr,32,3,4,uuid));
}
"""
        code += r"""
#include <atomic>
#include <condition_variable>
#include <mutex>
#include <thread>
#include <unordered_set>
#include <vector>
using VkPipeline = unsigned;
struct SpirvShaderTranslator {
  struct Modification {
    static constexpr uint64_t kFSINoDepthLateInterlock=1ull<<49, kPlainMask=~0ull<<53;
    static constexpr uint64_t PlainSlot(unsigned n) {return 1ull<<(53+n);}
  };
};
struct PipelineKey { uint64_t ps_hash, ps_modification; unsigned depth_format; unsigned texture_signs[1]{}; };
void order_test(bool single_scene) {
  bool specialize_signs=true;
  constexpr auto flag=1ull<<49;
  std::vector<PipelineKey> keys={{1,0,1},{2,flag,1},{3,0,0},{0x79CD7A11F5EF092Eull,0,1},{4,0,1}};
""" + apple_frame.WARM_ORDER + r"""
  assert(keys.size()==(single_scene?6:5));
  assert(keys[0].ps_hash==0x79CD7A11F5EF092Eull && keys[2].ps_hash==3);
  assert(keys[1].ps_hash==keys[0].ps_hash && keys[1].ps_modification==(1ull<<53));
  assert(keys[3].ps_hash==(single_scene?2:1));
  assert(keys[keys.size()-2].ps_hash==1 && keys.back().ps_hash==4);
}
struct Job { unsigned hash; };
int run_jobs(bool stopped) {
  order_test(stopped);
  std::atomic<bool> prewarm_stop{stopped};
  std::atomic<unsigned> prewarm_completed_count{0};
  std::vector<std::pair<unsigned, unsigned>> prewarm_completed;
  std::vector<Job> px_jobs;
  for(unsigned i=1;i<=264;++i) px_jobs.push_back({i});
  std::mutex prewarm_mutex;
  std::condition_variable px_warm_ready;
  std::unordered_set<unsigned> px_foreground{1,17,260}, px_compiling;
  auto CreatePipeline=[](const Job& j){return j.hash==7 ? 0u : j.hash;};
""" + apple_frame.WARM_WORKERS + r"""
  assert(px_compiling.empty());
  assert(prewarm_completed_count.load()==(stopped ? 0u : 261u));
  assert(created==(stopped ? 0u : 260u));
  std::unordered_set<unsigned> published;
  for(auto [key,handle]:prewarm_completed) {
    assert(!px_foreground.count(key) && published.insert(key).second);
    assert(handle==key || (key==7 && !handle));
  }
  return 0;
}
int verified=run_jobs(false)+run_jobs(true);
"""
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "policy.cpp"
            exe = Path(tmp) / "policy.exe"
            inc = str(ROOT / "ios/source-port")
            src.write_text(code, encoding="utf8")
            args = (["/nologo", "/EHsc", "/std:c++17", "/I"+inc, str(src), "/Fe:"+str(exe)]
                    if Path(compiler).stem.lower() == "cl"
                    else ["-std=c++17", "-pthread", "-I"+inc, str(src), "-o", str(exe)])
            subprocess.run([compiler, *args], cwd=tmp, check=True)
            subprocess.run([str(exe)], cwd=tmp, check=True)

    def test_renderer_resource_lifetimes(self):
        renderer = ROOT / "references/prototype-switch/prototype/src/native/native_renderer.cpp"
        if not renderer.exists():
            self.skipTest("pinned renderer checkout required")
        text = apple_frame.resource_safety(renderer.read_text(encoding="utf8"))
        load = text.split("uint32_t guest_address) {")[-1].split("  auto& shaders = impl_->shaders;")[0]
        self.assertLess(text.index("if (texture_set_cache.size() > 16384u - 2u)"),
                        text.index("tb = TextureBindings();"))
        self.assertNotIn("FlushSetCache()", text.split("tb = TextureBindings();")[1].split(
            "tb.set_generation = set_cache_generation;")[0])
        # Exercise the original loop bodies with a driver that returns a hard
        # allocation error or reports a full existing pool.
        loops = []
        for key in ("set_pool_used", "s.descriptor_pool_used"):
            pos = text.index(key + " >= ")
            start = text.rindex("    while (true) {", 0, pos)
            loops.append(text[start:text.index("\n  }", pos)])
        code = r"""
#include <algorithm>
#include <cassert>
#include <cstdint>
#include <unordered_map>
#include <atomic>
#include <vector>
#include <cstdio>
#include <cstdlib>
namespace xenos {enum class ShaderType {kVertex,kPixel};}
struct Known {int shader; uint64_t sample, verified_frame, head;};
struct State {std::unordered_map<uint64_t, Known> shaders_by_location; int active_vs,active_ps; uint64_t frame=3;} state;
auto* impl_=&state;
uint64_t XXH3_64bits(const uint32_t* a,size_t n){
  uint64_t h=0; for(size_t i=0;i<n/4;++i) h=h*31+a[i]; return h;
}
void load(const uint32_t* ucode, uint32_t dword_count, uint32_t guest_address) {
  auto type=xenos::ShaderType::kVertex;
""" + load + r"""
  impl_->active_vs=int(hash);
}
enum {VK_SUCCESS=0,VK_ERROR_FRAGMENTED_POOL=-12,VK_ERROR_OUT_OF_POOL_MEMORY=-1000,
      VK_DESCRIPTOR_TYPE_SAMPLED_IMAGE=1,VK_DESCRIPTOR_TYPE_SAMPLER,
      VK_DESCRIPTOR_TYPE_STORAGE_IMAGE,VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER,
      VK_STRUCTURE_TYPE_DESCRIPTOR_POOL_CREATE_INFO,VK_NULL_HANDLE=0};
using VkDescriptorPool=int; using VkResult=int;
struct VkDescriptorPoolSize{int type,count;};
struct VkDescriptorPoolCreateInfo{int sType,maxSets,poolSizeCount;VkDescriptorPoolSize* pPoolSizes;};
struct Info {int descriptorPool;};
#define REXLOG_ERROR(...) ((void)0)
struct Driver {
  int destroyed=0;
  void vkDestroyDescriptorPool(int,int pool,void*){assert(pool==2);++destroyed;}
  int calls=0,made=0,error=-2; bool always=false;
  int vkCreateDescriptorPool(int,void*,void*,int* p){*p=2;return ++made>3?-2:0;}
  int vkAllocateDescriptorSets(int,Info* info,int* out){
    ++calls; *out=42; return always || info->descriptorPool==1 || error==-2 ? error : 0;
  }
} driver;
Driver& dfn(){return driver;}
struct Submission {size_t descriptor_pool_used=0; std::vector<int> descriptor_pools{1};};
int allocate(bool persistent) {
  int vk=1,set=0;Info info{};bool use_static_constants=true;
  size_t set_pool_used=0;std::vector<int> set_pools{1}; Submission s;
  if(persistent){
""" + loops[0] + "\n  } else {\n" + loops[1] + r"""
  }
}
int main() {
  uint32_t words[177]={}; words[24]=1;
  auto old=XXH3_64bits(words,sizeof(words));
  state.shaders_by_location[4ull<<20 | 177ull<<2]={int(old),old,3,0};
  words[24]=2;load(words,177,4);
  int failures=state.active_vs!=int(XXH3_64bits(words,sizeof(words)));
  if(failures) std::puts("stale shader after address reuse");
  for(bool persistent : {false,true}){
    driver={};
    if(allocate(persistent)!=0 || driver.calls!=1 || driver.made!=0){
      std::puts("hard failure grew pool");++failures;
    }
    for(int e : {VK_ERROR_FRAGMENTED_POOL,VK_ERROR_OUT_OF_POOL_MEMORY}){
      driver={};driver.error=e;
      assert(allocate(persistent)==42 && driver.calls==2 && driver.made==1);
      driver={};driver.error=e;driver.always=true;
      assert(allocate(persistent)==0 && driver.calls==2 && driver.made==1);
      if(driver.destroyed!=1){std::puts("leaked fresh pool");++failures;}
    }
  }
  return failures;
}
"""
        compiler = shutil.which("cl") or shutil.which("clang++") or shutil.which("g++")
        if not compiler:
            self.skipTest("C++17 compiler required")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "resource.cpp"
            src.write_text(code, encoding="utf8")
            exe = Path(tmp) / "resource.exe"
            flags = (["/nologo", "/EHsc", "/std:c++17", str(src), "/Fe:"+str(exe)]
                     if Path(compiler).stem.lower() == "cl"
                     else ["-std=c++17", str(src), "-o", str(exe)])
            subprocess.run([compiler, *flags], cwd=tmp, check=True)
            subprocess.run([str(exe)], cwd=tmp, check=True, timeout=15)
