"""RAM21: full K80 issuer lease and cache maintenance for the CPU copy path."""
from capture26 import swap
from firmware26 import require

def strict_ring(text):
    start=text.index('int ZornGen7HostRing26::beginPresentation(uint32_t producer)')
    a=text.index('    if (producer > 0 &&',start)
    b=text.index('    if (!s.tryLockPresentationIssuer())',a)
    require('presentationCopyFence394' in text[a:b] and 'hwCompleted >= producer' in text[a:b]
            and 'if(completed<tail)' in text[b:] and 's.runtimeVm.hasPendingSubmissionResources()' in text[b:],
            'K80 copy fast path changed')
    return text[:a]+'''    // The physical NX panel still consumes an ordinary full CPU copy.
    // Exclude concurrent submitters until every copy helper has completed.
'''+text[b:]

def instrument(ref,out):
    name='Gen7HostRing26.cpp'
    (out/('NX721J'+name)).write_text(strict_ring((ref/('Zorn'+name)).read_text()))

def display(text):
    text=swap(text,'gZornFbCoh, "zorn_fb_coh", 1','gZornFbCoh, "zorn_fb_coh", 0')
    # Old observation was made after show had deliberately released its
    # source lease. Use the pre-release snapshot already made by scope 298.
    a=text.index('        if(producerFence) {\n            static uint32_t count=0;')
    b=text.index('        __atomic_fetch_add(&houji26Presents',a)
    require('zorn_gen7_present_ledger245(&tail,&done)' in text[a:b],'Unknown lease trace')
    text=text[:a]+text[b:]
    anchor='        copied278 = outcome298.copied;'
    text=swap(text,anchor,anchor+'''
        if (completed && copied278 && producerFence) {
            const auto &r=outcome298.record;
            static unsigned copies,misses,reuse,priorSid,priorFence,secondSid,secondFence;
            const bool known=r[0]==2 && r[2]==producerFence && r[3]==2 && r[8] && r[9] &&
                             r[10] && r[4] && r[5]==r[4] && r[5]>=producerFence;
            // The presenter is single-threaded. Only counts leave this worker.
            // A repeated IOSurface ID alone does not indicate a stale frame.
            const bool pair=r[6]==1 && r[7]!=0 && r[7]==secondSid && r[7]!=priorSid;
            if(pair)++reuse;
            const bool same=pair && r[15] && r[15]==secondFence;
            secondSid=priorSid;secondFence=priorFence;
            priorSid=r[6]==1?r[7]:0;priorFence=r[15];
            ++copies;if(!known)++misses;
            if(copies<=6 || !(copies&(copies-1)) || (!known && misses==1)) {
                nx6_emit(0x1ec,known?0:1,(uint64_t(copies)<<32)|producerFence,(uint64_t(r[4])<<32)|r[5]);
                nx6_emit(0x20b,int(!known),(uint64_t(reuse)<<32)|misses,
                         (uint64_t(r[15])<<32)|(uint64_t(r[6])<<2)|(pair?2u:0u)|(same?1u:0u));
            }
        }''')
    # Mirror the K80 display lease on the physical copy queue. Each non-null
    # layer gets exactly one use-count hold, including multi-layer duplicates.
    # Keep the actual scanout path's original use-count management separate.
    text=swap(text,'    bool fZornQueuedUse[SWAP_QUEUE]{};',
              '    bool fZornQueuedUse[SWAP_QUEUE]{};\n    bool fNxCopyUse[SWAP_QUEUE]{};')
    anchor='\tfZornWaitTicket[slot] = zornMySeq;'
    text=swap(text,anchor,anchor+'''
#ifdef ZORN_SCAN_LEASE
    fNxCopyUse[slot]=!zornMySeq;
    if(fNxCopyUse[slot])for(unsigned i=0;i<SWAP_LAYERS;++i)
        if(retained[i])zorn26_surface_kernel_use(retained[i],1);
#endif''')
    anchor='        const bool zornQueuedUse = fZornQueuedUse[fSwapFirst];'
    text=swap(text,anchor,anchor+'''
#ifdef ZORN_SCAN_LEASE
        const bool nxCopyUse=fNxCopyUse[fSwapFirst];
#endif''')
    anchor='\t\tif (zornQueuedUse && surfaces[0] != NULL) {'
    text=swap(text,anchor,'''        if(nxCopyUse)for(unsigned i=0;i<SWAP_LAYERS;++i)
            if(surfaces[i])zorn26_surface_kernel_use(surfaces[i],-1);
'''+anchor)
    return text

def writer(text):
    # Share unused file capacity with graphics. Max 60 periodic
    # batches fit. All buckets plus the reserved event zero fit in 8192.
    return swap(text,'''    const unsigned limit=code==0x124?6000:periodic?1152:key?192:832;
    unsigned *bucket=code==0x124?&files:periodic?&samples:key?&critical:&other;
    if (__atomic_add_fetch(bucket,1u,__ATOMIC_RELAXED)>limit) {''','''    static unsigned shared;
    static_assert(6192+1152+832+1<=NxTrace::MaxEvents);
    const unsigned limit=code==0x124?6000:periodic?1152:key?384:832;
    unsigned *bucket=code==0x124?&files:periodic?&samples:key?&critical:&other;
    if (__atomic_add_fetch(bucket,1u,__ATOMIC_RELAXED)>limit ||
        ((bucket==&files || bucket==&critical) &&
          __atomic_add_fetch(&shared,1u,__ATOMIC_RELAXED)>6192)) {''')
