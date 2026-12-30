// NX721J APPS SMMUv2, legacy SMR.VALID. See local SmmuTakeover.h and
// Sm8650AppsSmmuPlan.h. Inactive entries need not have zero reset values.
// Keep the full rejected-candidate census even if no route can be acquired.
struct Census {
    unsigned valid,invalid,clean,reset,residue,unknown;
    unsigned idleZero,idleNonzero,stageOne,stageTwoReset;
    uint32_t idleOr,idleAnd;
    unsigned occupied,enabled,asid,ctl,tables,fsr,actlr,foreign,eligible;
    unsigned slotRank,bankRank,zeroAux,observedAux,otherAux;
    uint32_t invalidExample,idleCtl,idleActlr;
};

// M gates translation in this SMMUv2 context. Neither a disabled
// context nor a particular SCTLR reset image establishes ownership.
constexpr uint32_t TranslationEnabled=1u;
inline bool disabled(uint32_t ctl) {
    return ctl!=UINT32_MAX && !(ctl&TranslationEnabled);
}
inline ArmSmmu4KStatus select(const ArmSmmu4KIo &io,unsigned ufsBank,Plan &out,Census &stats) {
    out={};stats={};
    if (io.register_bytes!=ApertureBytes || !io.read32 || !io.read64 || ufsBank>=ContextCount)
        return ArmSmmu4KArgument;
    Plan plan{};
    uint32_t faults=0;
    auto rd=[&](size_t a,uint32_t &v){return io.read32(io.cookie,a,&v);};
    if (rd(0,plan.control)||rd(0x20,plan.id0)||rd(0x24,plan.id1)||rd(0x28,plan.id2)||rd(0x48,faults))
        return ArmSmmu4KIoError;
    if (faults) return ArmSmmu4KFault;
    if (plan.id0!=BoardId0 || plan.id1!=BoardId1 || plan.id2!=BoardId2 ||
        (plan.control & 0x40f)!=0x406) return ArmSmmu4KUnsupported;
    const unsigned pageShift=(plan.id1>>31)?16:12;
    const unsigned basePages=1u<<(((plan.id1>>28)&7u)+1);
    const unsigned stage2Only=(plan.id1>>16)&255u;
    plan.contextBase=size_t(basePages)<<pageShift;
    if ((size_t(1)<<pageShift)!=PageBytes || plan.contextBase*2!=ApertureBytes ||
        ContextCount>basePages || stage2Only>=ContextCount || (plan.id0&0x100u))
        return ArmSmmu4KUnsupported;
    bool used[ContextCount]{},asids[ContextCount]{};
    for(unsigned i=0;i<stage2Only;++i)used[i]=true;
    used[ufsBank]=true;
    used[0]=true; // leave low bank zero untouched
    auto &d=plan.domains[0];
    for (unsigned i=0;i<GroupCount;++i) {
        uint32_t smr=0,route=0;
        if (rd(0x800+4*i,smr)||rd(0xc00+4*i,route)) return ArmSmmu4KIoError;
        if (smr&0x80000000u) {
            ++stats.valid;
            const unsigned mask=(smr>>16)&0x7fff;
            if (!((smr^UsbSid)&~mask&0x7fff))return ArmSmmu4KOverlap;
            if (!(route&0x30000u) && (route&255u)<ContextCount)used[route&255u]=true;
            continue;
        }
        ++stats.invalid;
        if (stats.invalid==1) stats.invalidExample=route;
        // Never adopt an active, masked, unrelated preconfigured or
        // implementation-defined entry. SHCFG bits on invalid slots are
        // immaterial; publishing always requires a new, verified FAULT first.
        const uint32_t type=route&~0x300u;
        if ((smr && smr!=UsbSid) || (type && type!=Fault && type!=0x10000u)) {
            ++stats.unknown;continue;
        }
        unsigned rank=0;
        if (!smr && (!route || route==Fault)) {rank=1;++stats.clean;}
        else if (!smr) {rank=2;++stats.reset;}
        else {rank=3;++stats.residue;}
        if (!stats.slotRank || rank<stats.slotRank) {
            d.route={i,UsbSid};d.originalS2cr=route;d.originalSmr=smr;stats.slotRank=rank;
        }
    }
    for (unsigned i=0;i<ContextCount;++i) {
        uint32_t ctl=0,cba2r=0,cid=0;
        const size_t cb=plan.contextBase+i*PageBytes;
        if(rd(cb,ctl)||ctl==UINT32_MAX) return ArmSmmu4KIoError;
        if(disabled(ctl))continue;
        used[i]=true;++stats.enabled;
        if(rd(0x1800+4*i,cba2r))return ArmSmmu4KIoError;
        if(cba2r&1) {
            uint64_t t0=0,t1=0;
            if(io.read64(io.cookie,cb+0x20,&t0)||io.read64(io.cookie,cb+0x28,&t1))return ArmSmmu4KIoError;
            if((t0>>48)<ContextCount)asids[t0>>48]=true;
            if((t1>>48)<ContextCount)asids[t1>>48]=true;
        } else {
            if(rd(cb+0x34,cid))return ArmSmmu4KIoError;
            if((cid&255)<ContextCount)asids[cid&255]=true;
        }
    }
    for (unsigned i=ContextCount;i-- > 0;) {
        if (used[i]) {++stats.occupied;continue;}
        if (asids[i]) {++stats.asid;continue;}
        const size_t cb=plan.contextBase+i*PageBytes;
        ArmSmmu4KContextImage saved{};
        uint32_t fsr=0,actlr=0;
        if(!readImage(io,plan.contextBase,i,saved)||rd(cb+0x58,fsr)||rd(cb+4,actlr))return ArmSmmu4KIoError;
        if(!disabled(saved.sctlr)) return ArmSmmu4KStateMismatch;
        if(saved.cbar==UINT32_MAX || saved.cba2r==UINT32_MAX) {++stats.foreign;continue;}
        if (saved.ttbr0 || saved.ttbr1) {++stats.tables;continue;}
        if (fsr) {++stats.fsr;continue;}
        // All 64 RAM8 candidate banks reported 3. The NX721J FDT has no
        // USB ACTLR override. Retain the existing per-bank checks.
        if (!actlr) ++stats.zeroAux;
        else if (actlr==IdleActlr) ++stats.observedAux;
        else {++stats.otherAux;++stats.actlr;stats.idleActlr=actlr;continue;}
        if (((saved.cbar>>16)&3u)>=2u) {++stats.foreign;continue;}
        // Like the SM8650 APPs planner, classify by CBAR type and M.
        // All inactive SCTLR fields are retained for the two-scan identity
        // check only. Never reuse this register image as the new policy.
        if ((saved.cbar>>16)&1u) ++stats.stageOne; else ++stats.stageTwoReset;
        if (saved.sctlr) ++stats.idleNonzero; else ++stats.idleZero;
        stats.idleAnd=stats.eligible?(stats.idleAnd&saved.sctlr):saved.sctlr;
        stats.idleOr|=saved.sctlr;
        ++stats.eligible;
        const unsigned rank=actlr?2u:1u;
        if (!stats.bankRank || rank<stats.bankRank) {
            d.bank=i;d.originalActlr=actlr;d.originalContext=saved;stats.bankRank=rank;
        }
    }
    if(!stats.slotRank || !stats.bankRank)return ArmSmmu4KCapacity;
    out=plan;
    return ArmSmmu4KSuccess;
}
