// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
#include <stdint.h>
#include "ZornK80AutorefreshPeriod347.h"

// Preserve the K80 transaction and its guards. Read the actual inherited
// mode; only the three modes already defined by that implementation qualify.
namespace NxCadence29 {
namespace P=ZornK80AutorefreshPeriod347;
namespace C=ZornDpuCommandTransfer339;
namespace A=ZornDpuAutoRefreshTransfer340;
enum Field : unsigned {
 Kind,From,To,State,Keep,Polls,SavedVsync,Busy,Line,Counter,BeginUs,EndUs,
 InitialConfig,LastConfig,InitialVsync,LastVsync,TearEnable,InitialDsi,LastDsi,DsiStatus,
 Reads,Writes,LastCall,LastOffset,LastValue,LastOK,SelectedFirst,SelectedSecond,Words
};
static_assert(Words==28);
using Values=uint32_t[Words];
enum Call : uint32_t {Lease=1,ReadIntf,ReadTear,ReadDsi,WriteIntf,Delay,Clock};
inline bool known(uint32_t config){return config==P::Inherited || P::liveConfig(config);}
struct Published {
 unsigned sequence=0,cells[Words]{};
 void publish(const Values &v){
  __atomic_fetch_add(&sequence,1u,__ATOMIC_ACQ_REL);
  for(unsigned i=0;i<Words;i++)__atomic_store_n(cells+i,v[i],__ATOMIC_RELAXED);
  __atomic_fetch_add(&sequence,1u,__ATOMIC_RELEASE);
 }
 unsigned read(uint32_t *out)const{
  for(unsigned tries=0;tries<3;tries++){
   const unsigned n=__atomic_load_n(&sequence,__ATOMIC_ACQUIRE);
   if(!n || (n&1u))continue;
   for(unsigned i=0;i<Words;i++)out[i]=__atomic_load_n(cells+i,__ATOMIC_RELAXED);
   __atomic_thread_fence(__ATOMIC_ACQUIRE);
   if(n==__atomic_load_n(&sequence,__ATOMIC_ACQUIRE))return n/2;
  }
  for(unsigned i=0;i<Words;i++)out[i]=0;
  return 0;
 }
};
template<class Port>
struct Observed {
 Port &port;Values &v;
 void call(Call kind,uint32_t offset,uint32_t value,bool ok){
  v[LastCall]=kind;v[LastOffset]=offset;v[LastValue]=value;v[LastOK]=ok;
 }
 void initial(Field first,Field last,uint32_t bit,uint32_t value){
  if(!(v[Reads]&bit))v[first]=value;
  v[last]=value;v[Reads]|=bit;
 }
 bool lease(){bool ok=port.lease();call(Lease,0,0,ok);return ok;}
 bool readIntf(uint32_t offset,uint32_t &value){
  bool ok=port.readIntf(offset,value);call(ReadIntf,offset,ok?value:0,ok);
  if(ok && offset==C::AutoRefreshConfig)initial(InitialConfig,LastConfig,1,value);
  if(ok && offset==P::TearSyncVsync)initial(InitialVsync,LastVsync,2,value);
  return ok;
 }
 bool readTear(uint32_t offset,uint32_t &value){
  bool ok=port.readTear(offset,value);call(ReadTear,offset,ok?value:0,ok);
  if(ok && offset==A::TearEnable){v[TearEnable]=value;v[Reads]|=4;}
  return ok;
 }
 bool readDsi(uint32_t offset,uint32_t &value){
  bool ok=port.readDsi(offset,value);call(ReadDsi,offset,ok?value:0,ok);
  if(ok && offset==C::DsiInterrupt)initial(InitialDsi,LastDsi,8,value);
  if(ok && offset==A::DsiStatus){v[DsiStatus]=value;v[Reads]|=16;}
  return ok;
 }
 bool writeIntf(uint32_t offset,uint32_t value){
  bool ok=port.writeIntf(offset,value);call(WriteIntf,offset,value,ok);
  v[Writes]+=1u+(ok?1u<<16:0u);return ok;
 }
 uint64_t nowUs(){auto n=port.nowUs();call(Clock,0,uint32_t(n),true);return n;}
 void delayMs(unsigned ms){port.delayMs(ms);call(Delay,0,ms,true);}
};
template<class Port,class Publish>
bool capture(Port &port,uint32_t &mode,Publish publish){
 Values v{};v[Kind]=1;v[To]=P::Manual;v[BeginUs]=uint32_t(port.nowUs());
 Observed<Port> p{port,v};uint32_t first=0,second=0,vsync=0,tear=0,dsi=0;
 const bool readable=p.lease() && p.readIntf(C::AutoRefreshConfig,first) &&
  p.readIntf(P::TearSyncVsync,vsync) && p.readTear(A::TearEnable,tear) &&
  p.readDsi(C::DsiInterrupt,dsi) && p.readIntf(C::AutoRefreshConfig,second) && p.lease();
 const bool valid=readable && first==second && known(first);
 v[SelectedFirst]=first;v[SelectedSecond]=second;v[From]=first;
 v[State]=uint32_t(valid?P::State::Applied:P::State::NotQualified);
 v[EndUs]=uint32_t(port.nowUs());publish(v);
 if(valid)mode=first;return valid;
}
template<class Port,class Publish>
P::Report change(Port &port,uint32_t from,uint32_t to,bool manual,Publish publish){
 Values v{};v[Kind]=2;v[From]=from;v[To]=to;v[BeginUs]=uint32_t(port.nowUs());
 v[SelectedFirst]=v[SelectedSecond]=from;
 Observed<Port> observed{port,v};
 const auto r=P::change(observed,from,to,manual);
 v[State]=uint32_t(r.state);v[Keep]=r.keepResources;v[Polls]=r.polls;v[SavedVsync]=r.savedVsync;
 v[Busy]=r.lastBusy;v[Line]=r.lastLine;v[Counter]=r.lastCounter;
 v[EndUs]=uint32_t(port.nowUs());publish(v);return r;
}
}
