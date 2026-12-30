"""Compile the NX769J-derived bus into the existing NX721J touch object slot."""
import json
import hashlib
import shutil
import subprocess
import tempfile
from pathlib import Path

import timeout26
from firmware26 import require,sha

HERE=Path(__file__).resolve().parent
OBJECT="1305-NX721JTouch26.cpo"
SOURCES=("NX721JTouchGpio26.cpp","NX721JTouchBus26.inc","NX721JTouchBus26.h","NX721JGoodix26.h","NX721JHome26.inc","NX721JHomePolicy26.h","NX721JTouchLayout26.h")
GOODIX_BASELINE_SHA="5ee527ef26c2dbd091fe30cbb6e25cdae1f332cbffaac7486c0d8675fe901b8b"


def profile_source(height_fill):
    prefix=""
    if height_fill:
        import iphone_display26
        require((iphone_display26.WIDTH,iphone_display26.HEIGHT)==(1206,2622),"Touch canvas drift")
        prefix="#define NX721J_TOUCH_HEIGHT_FILL26 1\n#define NX721J_TOUCH_WIDTH26 1206\n#define NX721J_TOUCH_HEIGHT26 2622\n"
    return prefix+'#include "'+str(HERE/SOURCES[0])+'"\n'


def reference(base):
    root=base/"references/UniXNU-nx769j"
    return {name:sha(root/"package/touch"/name) for name in ("GoodixBus.cpp","GoodixBus.h","GoodixTouch.cpp")}


def board_evidence(base):
    dt=base/".local-build/nx26/hi-ram/recovery-layout.dtb"
    touch="/soc/qcom,qupv3_1_geni_se@ac0000/spi@a90000/goodix-berlin@0"
    rail="/soc/rsc@17a00000/drv@2/rpmh-regulator-ldob12/regulator-pm-humu-l12"
    def words(node,key):
        return [int(x,16) for x in subprocess.check_output(["fdtget","-tx",str(dt),node,key],text=True).split()]
    require(words(touch,"goodix,reset-gpio")[1:]==[161,0]
            and words(touch,"goodix,irq-gpio")[1:]==[162,0]
            and words(touch,"avdd-enable-gpio")[1:]==[28,0]
            and words(touch,"goodix,panel-max-x")==[17856]
            and words(touch,"goodix,panel-max-y")==[39680]
            and words(touch,"vdd-supply")==words(rail,"phandle")
            and words(rail,"regulator-min-microvolt")==[1800000]
            and words(rail,"regulator-max-microvolt")==[1800000],"NX721J board touch facts changed")
    return dict(recovery_dtb_sha256=sha(dt),touch_node=touch,rail_node=rail,
                voltage_uv=1800000,source="archived NX721J Recovery DT; current SPI binding matched during log acquisition")


def compile_touch(kernel,dest,report,*,height_fill=False):
    base=kernel.parents[2];ref=base/"references/UniXNU-zorn"
    original=timeout26.OBJECT
    timeout26.OBJECT=OBJECT
    try:
        build=timeout26.compiler(ref,kernel)
    finally:
        timeout26.OBJECT=original
    source=HERE/"NX721JTouch26.cpp";baseline=kernel/"board-objs"/OBJECT
    with tempfile.TemporaryDirectory(dir=report) as tmp:
        tmp=Path(tmp)
        # The original object was compiled with the original protocol header.
        # Reproduce that exact input with a VFS overlay, rather than weakening
        # its byte-equality check after editing the active protocol header.
        header=subprocess.check_output(['git','-C',str(HERE.parent),'show','HEAD:ios26/NX721JGoodix26.h'])
        require(hashlib.sha256(header).hexdigest()==GOODIX_BASELINE_SHA,'Original Goodix header changed')
        old=tmp/'baseline-goodix.h';old.write_bytes(header)
        overlay=tmp/'baseline-vfs.json';overlay.write_text(json.dumps({'version':0,'roots':[
            {'type':'file','name':str(HERE/'NX721JGoodix26.h'),'external-contents':str(old)}]}))
        build(source,tmp/"baseline.o",tmp/"logs",extra_flags=('-ivfsoverlay',str(overlay)))
        require(sha(tmp/"baseline.o")==sha(baseline),"Touch baseline not byte-exact")
        target=dest/"board-objs"/OBJECT
        emitted=report/"NX721JTouchProfile26.cpp";emitted.write_text(profile_source(height_fill))
        build(emitted,target,tmp/"logs")
        require(sha(target)!=sha(baseline),"Touch object unchanged")
        symbols=subprocess.check_output(["xcrun","nm",target],text=True)
        require("_zorn26_touch_platform_start" in symbols,"Missing touch startup")
        record=dict(builder=sha(Path(__file__)),sources={n:sha(HERE/n) for n in SOURCES},
                    reference=reference(base),board=board_evidence(base),baseline=sha(baseline),object=sha(target),
                    baseline_protocol_sha256=GOODIX_BASELINE_SHA,
                    object_slot=OBJECT,transport="GPIO-SPI-mode0",iovdd="ldob12-1800mV",
                    avdd_gpio=28,reset_gpio=161,irq_gpio=162,spi_gpio=[48,49,50,51],
                    raw_limits=[17856,39680],coordinate_mapping="height-fill-centred-crop" if height_fill else "normalized-full-panel",
                    profile_source=sha(emitted),height_fill=height_fill,
                    protocol_contact_policy="NX769J-Berlin-skip-stylus-1-and-3",
                    home_object=sha(target),
                    home_policy=dict(delay_seconds=120,count=3,hold_ms=100,interval_seconds=30),
                    flash_firmware=False,hardware_validated=False)
    for name in SOURCES:shutil.copyfile(HERE/name,report/name)
    (report/"touch-gpio.json").write_text(json.dumps(record,indent=2)+"\n")
    print("PASS original touch object byte-exact; rebuilt NX721J GPIO SPI bus and iOS26 HID",flush=True)


def check_kernel(base,folder):
    record=json.loads((folder/"touch-gpio.json").read_text())
    require(record["builder"]==sha(Path(__file__)) and record["sources"]=={n:sha(HERE/n) for n in SOURCES}
            and record["reference"]==reference(base) and record["board"]==board_evidence(base)
            and record["baseline"]!=record["object"]
            and record["kernel_sha256"]==sha(folder/"linked/kernel.macho"),"Touch receipt drift")
    for name in SOURCES:require(sha(folder/name)==sha(HERE/name),"Touch source copy drift")
    emitted=folder/"NX721JTouchProfile26.cpp"
    require(record['height_fill'] in (True,False) and record['profile_source']==sha(emitted)
            and emitted.read_text()==profile_source(record['height_fill']),"Touch transform profile drift")
    require(record['coordinate_mapping']==('height-fill-centred-crop' if record['height_fill'] else 'normalized-full-panel')
            and record['protocol_contact_policy']=='NX769J-Berlin-skip-stylus-1-and-3',"Touch contact policy drift")
    require(b"NX721J HOME" in (folder/"linked/kernel.macho").read_bytes(),"Missing Home implementation")
    require(b"NX721J TOUCH" in (folder/"linked/kernel.macho").read_bytes(),"Missing bus implementation")
    return record
