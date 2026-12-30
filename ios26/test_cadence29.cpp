// SPDX-License-Identifier: BSD-2-Clause-Patent
#include <cassert>
#include <cstdio>
#include <vector>
#include <array>
#include "NX721JCadence29.h"
namespace N=NxCadence29;namespace P=ZornK80AutorefreshPeriod347;namespace C=ZornDpuCommandTransfer339;namespace A=ZornDpuAutoRefreshTransfer340;
struct Port {
 uint32_t cfg=P::Inherited,vsync=P::ExternalTe|0x123,irq=0;
 unsigned operations=0,failAt=0,writes=0,reads=0,delay=0;uint64_t clock=100;
 bool changing=false,stale=false;
 bool step(){return ++operations!=failAt;}
 bool lease(){return step();}
 uint64_t nowUs(){return ++clock;}
 void delayMs(unsigned ms){clock+=delay?delay:ms*1000;}
 bool readIntf(uint32_t off,uint32_t &value){
  if(!step())return false;
  value=off==C::AutoRefreshConfig?cfg:off==P::TearSyncVsync?vsync:off==A::WriteLine?2480:off==C::InterfaceFrames?55:0;
  if(off==C::AutoRefreshConfig && changing && ++reads==2)value=0x80000002;
  return true;
 }
 bool readTear(uint32_t off,uint32_t &v){v=0;return step();}
 bool readDsi(uint32_t off,uint32_t &v){v=irq;return step();}
 bool writeIntf(uint32_t off,uint32_t value){
  if(!step())return false;++writes;
  if(!stale){if(off==C::AutoRefreshConfig)cfg=value;else {assert(off==P::TearSyncVsync);vsync=value;}}
  return true;
 }
};
int main(){
 static_assert(N::Words==28);
 unsigned published=0;N::Values latest{};
 auto publish=[&](const N::Values &v){for(unsigned i=0;i<N::Words;i++)latest[i]=v[i];++published;};
 for(uint32_t initial:{P::Inherited,0x80000001u,0x80000002u}){
  Port port;port.cfg=initial;uint32_t selected=0;
  assert(N::capture(port,selected,publish) && selected==initial && !port.writes);
  assert(latest[N::Kind]==1 && latest[N::SelectedFirst]==initial && latest[N::SelectedSecond]==initial);
  auto r=N::change(port,initial,P::Manual,true,publish);
  assert(r.state==P::State::Applied && r.keepResources && port.cfg==P::Manual && port.writes==4);
  assert(latest[N::InitialConfig]==initial && latest[N::LastConfig]==P::Manual);
  assert(latest[N::Polls]==2 && latest[N::Reads]==31 && latest[N::Writes]==0x40004);
  assert(N::change(port,P::Manual,initial,true,publish).state==P::State::Applied);
  assert(port.cfg==initial && port.vsync==(P::ExternalTe|0x123));
 }
 for(uint32_t unknown:{0u,60u,0x80000003u,0x80010001u}){
  Port port;port.cfg=unknown;uint32_t selected=0xa5a5;
  assert(!N::capture(port,selected,publish) && !port.writes && selected==0xa5a5);
  assert(latest[N::SelectedFirst]==unknown && latest[N::State]==uint32_t(P::State::NotQualified));
 }
 Port unstable;unstable.changing=true;uint32_t selected=0;
 assert(!N::capture(unstable,selected,publish) && !unstable.writes);
 Port normal;assert(N::change(normal,P::Inherited,P::Manual,true,publish).state==P::State::Applied);
 const unsigned limit=normal.operations;
 for(unsigned fault=1;fault<=limit;fault++){
  Port port;port.failAt=fault;
  const auto r=N::change(port,P::Inherited,P::Manual,true,publish);
  assert(r.state!=P::State::Applied);
  if(port.writes)assert(r.keepResources);
  assert(latest[N::State]==uint32_t(r.state) && latest[N::Keep]==unsigned(r.keepResources));
 }
 Port slow;slow.delay=60000;
 assert(N::change(slow,P::Inherited,P::Manual,true,publish).state==P::State::Disabled);
 assert(latest[N::Keep] && latest[N::EndUs]-latest[N::BeginUs]>50000);
 Port stale;stale.stale=true;
 assert(N::change(stale,P::Inherited,P::Manual,true,publish).state==P::State::StartChanged);
 assert(latest[N::Keep] && latest[N::LastCall]==N::ReadIntf);
 N::Published record;uint32_t values[N::Words]{};assert(!record.read(values));
 record.publish(latest);assert(record.read(values)==1);
 for(unsigned i=0;i<N::Words;i++)assert(values[i]==latest[i]);
 puts("PASS three existing K80 refresh modes, exact restore, unknown/changing mode refusal, every I/O failure, late drain, stale write and coherent transaction publication");
}
