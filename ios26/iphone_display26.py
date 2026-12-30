"""Apply the requested iPhone 17 Pro / iPhone18,1 display geometry."""
from pathlib import Path
import json
import re
import subprocess
import tempfile
import ui_identity26
from firmware26 import require,sha

HERE=Path(__file__).resolve().parent
WIDTH,HEIGHT,SCALE,DPI=1206,2622,3,460
MODEL=ui_identity26.SYSTEM_MODEL.rstrip(b'\0').decode('ascii')
DEFINES={'kFBDefaultWidth':(1125,WIDTH),'kFBDefaultHeight':(2436,HEIGHT),
         'kFBDotsPerInch':(458,DPI),'kFBPointsWide':(375,402),'kFBPointsHigh':(812,874)}

ASPECT_AXES = r'''
// Use the panel height as the single scale for both axes. Quantize rectangle
// edges only after the common transform; clip symmetrically about the centre.
static bool
nx721jHeightFillAxes(int32_t dx, int32_t dy, int32_t dw, int32_t dh,
    uint32_t width, uint32_t height, uint32_t panelWidth, uint32_t panelHeight,
    Zorn26PanelAxis &x, Zorn26PanelAxis &y)
{
    // Bound the products for adversarial signed origins as well as real UI.
    if (dw <= 0 || dh <= 0 || !width || !height || !panelWidth || !panelHeight ||
        width > 16384 || height > 16384 || panelWidth > 16384 || panelHeight > 16384)
        return false;
    const int64_t denominator = 2 * int64_t(height);
    auto nearest = [&](int64_t n) -> int64_t {
        return n < 0 ? -((-n + denominator / 2) / denominator) :
            (n + denominator / 2) / denominator;
    };
    auto axis = [&](int32_t origin, int32_t extent, uint32_t panel,
                    int64_t translation, Zorn26PanelAxis &result) -> bool {
        const int64_t first = nearest(2 * int64_t(origin) * panelHeight + translation);
        const int64_t end = nearest(2 * (int64_t(origin) + extent) * panelHeight + translation);
        if (first < INT32_MIN || end > INT32_MAX || end <= first ||
            end - first > INT32_MAX || end <= 0 || first >= panel) return false;
        result = {int32_t(first), int32_t(end), first < 0 ? 0 : int32_t(first),
                  end > panel ? int32_t(panel) : int32_t(end)};
        return true;
    };
    const int64_t centre = int64_t(panelWidth) * height - int64_t(width) * panelHeight;
    return axis(dx, dw, panelWidth, centre, x) && axis(dy, dh, panelHeight, 0, y);
}
'''


NX_SPAN=r'''
    // K80's 25:32 phase table is only for 1125 -> 1440. In the cropped
    // Z60U 1206 -> 1140 case adjacent columns advance by one or two.
    // Share the interior contributors in runs of four. Use the original
    // table weights and scalar edges, including after any flat prefix.
    if (width==1140 && sourceWidth==1206 && n>=16) {
        uint32_t i=0;
        while (n-i>=4) {
            const unsigned c=column[i];
            if (column[i+3]!=c+3 || c+4>=1206 || !weights[i+3]) {
                out[i]=weights[i] ? blend(from[c],from[c+1],weights[i]) : from[c];
                ++i;
                continue;
            }
            const uint32_t a=from[c],b=from[c+1],d=from[c+2],e=from[c+3],f=from[c+4];
            out[i]=blend(a,b,weights[i]);
            out[i+1]=blend(b,d,weights[i+1]);
            out[i+2]=blend(d,e,weights[i+2]);
            out[i+3]=blend(e,f,weights[i+3]);
            i+=4;
        }
        renderFilteredSpan(from,column+i,weights+i,out+i,n-i);
        return;
    }
'''

NX_TIMING=r'''
static uint64_t nxDrawStats[6],nxDrawPrevious;
extern "C" void nxDrawCounters(uint64_t *out) {
    for(unsigned i=0;i<6;++i) out[i]=__atomic_load_n(&nxDrawStats[i],__ATOMIC_RELAXED);
}
static void nxDrawRecord(uint64_t ready,uint64_t drawn) {
    const uint64_t prev=__atomic_exchange_n(&nxDrawPrevious,drawn,__ATOMIC_RELAXED);
    uint64_t ns=0;
    if (prev && drawn>prev) {
        absolutetime_to_nanoseconds(drawn-prev,&ns);
        const unsigned slot=ns<=20000000?0:ns<=34000000?1:ns<=80000000?2:3;
        __atomic_fetch_add(&nxDrawStats[slot],1,__ATOMIC_RELAXED);
    }
    if (drawn>=ready) {
        absolutetime_to_nanoseconds(drawn-ready,&ns);
        __atomic_fetch_add(&nxDrawStats[4],ns/1000,__ATOMIC_RELAXED);
        if (ns>16000000) __atomic_fetch_add(&nxDrawStats[5],1,__ATOMIC_RELAXED);
    }
}
'''


def source(text):
    original=text
    for anchor,extra in [('    if (width != 1440 || sourceWidth != 1125 || n < 64) {',NX_SPAN),
                         ('static uint64_t houji26Swaps, houji26Presents;',NX_TIMING),
                         ('__atomic_fetch_add(&houji26Presents, 1ULL, __ATOMIC_RELEASE);','nxDrawRecord(ready,drawn);\n        ')]:
        require(text.count(anchor)==1,'K80 panel path changed')
        text=text.replace(anchor,extra+anchor)
    for key,(old,new) in DEFINES.items():
        pattern=r'(#define\s+'+key+r'\s+)'+str(old)+r'\b'
        text,n=re.subn(pattern,lambda m:m[1]+str(new),text)
        require(n==1,'Display definition drift '+key)
    anchor='\n#endif\n\n/*\n * The rows of one layer'
    require(text.count(anchor)==1,'Panel geometry helper boundary changed')
    text=text.replace(anchor,ASPECT_AXES+anchor)
    before='''\tif (!zorn26PanelAxis(dx, dw, fWidth, presentWidth, x) ||
\t    !zorn26PanelAxis(dy, dh, fHeight, presentHeight, y)) {'''
    after='''\tconst bool geometryAccepted = logical ?
        (zorn26PanelAxis(dx, dw, fWidth, presentWidth, x) &&
         zorn26PanelAxis(dy, dh, fHeight, presentHeight, y)) :
        nx721jHeightFillAxes(dx, dy, dw, dh, fWidth, fHeight, presentWidth, presentHeight, x, y);
    if (!geometryAccepted) {'''
    require(text.count(before)==1,'Panel layer transform changed')
    text=text.replace(before,after)
    anchor='\tfColumn = IONewZero(uint32_t, fPanelWidth);'
    require(text.count(anchor)==1,'Display geometry log anchor changed')
    text=text.replace(anchor,
        f'    printf("NX721J IPHONE DISPLAY model={MODEL} logical=%ux%u scale=3 dpi=460 panel=%ux%u stride=%u\\n",\n'
        '           fWidth,fHeight,fPanelWidth,fPanelHeight,fRowBytes);\n'+anchor)
    require(text!=original,'Display geometry unchanged')
    return text


def compile_display(kernel,dest,report):
    recipe,=(kernel/'obj26').rglob('MiniIOMobileFramebuffer.cpo.json')
    r=json.loads(recipe.read_text().strip().rstrip(','));path=Path(r['file'])
    baseline=recipe.with_suffix('');args=list(r['arguments'])
    oi=args.index('-o')+1;si=args.index(str(path))
    emitted=report/'NX721JIPhoneDisplay26.cpp'
    import p0_26
    emitted.write_text(p0_26.display_source(source(path.read_text())))
    target=dest/'obj26'/baseline.relative_to(kernel/'obj26')
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        tmp=Path(tmp);args[oi]=str(tmp/'baseline.o')
        subprocess.run(args,cwd=r['directory'],check=True)
        require(sha(tmp/'baseline.o')==sha(baseline),'Display original object is not byte-exact')
        args[si]=str(emitted);args[oi]=str(target);args+=['-iquote',str(path.parent)]
        if p0_26.full_display():
            import native_display28
            overlay=native_display28.stage(report/'gpu-sources/display-native')
            args+=['-ivfsoverlay',str(overlay),'-iquote',str(overlay.parent)]
        subprocess.run(args,cwd=r['directory'],check=True)
    record=dict(builder=sha(Path(__file__)),source=sha(emitted),baseline=sha(baseline),object=sha(target),
                slot=str(target.relative_to(dest)),width=WIDTH,height=HEIGHT,scale=SCALE,dpi=DPI,
                points=[402,874],model=MODEL,marketing_model=ui_identity26.MARKETING_MODEL,
                panel=[1116,2480],panel_stride=4464,
                physical_scanout_unchanged=True,normalized_touch_unchanged=False,hardware_validated=False,
                panel_transform='height-fill-centred-horizontal-crop',uniform_scale=[1240,1311])
    (report/'iphone-display.json').write_text(json.dumps(record,indent=2)+'\n')
    print('PASS exact display baseline; compiled '+MODEL+' 1206x2622 @3x / 460ppi',flush=True)


def check_kernel(base,result):
    import p0_26
    r=json.loads((result/'iphone-display.json').read_text());kernel=base/'.local-build/nx26/kernel'
    path=kernel/'xnu-src/iokit/Kernel/MiniIOMobileFramebuffer.cpp'
    require(r['builder']==sha(Path(__file__)) and r['source']==sha(result/'NX721JIPhoneDisplay26.cpp') and
            (result/'NX721JIPhoneDisplay26.cpp').read_text()==p0_26.display_source(source(path.read_text())),'Display source receipt drift')
    require((r['width'],r['height'],r['scale'],r['dpi'],r['points'],r['model'])==
            (WIDTH,HEIGHT,SCALE,DPI,[402,874],MODEL),'Display model/geometry mismatch')
    require(r['baseline']==sha(kernel/r['slot']) and r['baseline']!=r['object'] and
            r['kernel_sha256']==sha(result/'linked/kernel.macho'),'Display kernel binding drift')
    require(r['panel_transform']=='height-fill-centred-horizontal-crop'
            and r['uniform_scale']==[1240,1311],'Non-uniform panel scale')
    touch=json.loads((result/'touch-gpio.json').read_text())
    require(touch['height_fill'] and touch['coordinate_mapping']=='height-fill-centred-crop',
            'Touch inverse does not match the panel transform')
    require(('NX721J IPHONE DISPLAY model='+MODEL+' logical=').encode() in (result/'linked/kernel.macho').read_bytes(),
            'Display diagnostic missing from linked kernel')
    return r
