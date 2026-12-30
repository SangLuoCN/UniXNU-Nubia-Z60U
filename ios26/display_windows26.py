"""Per-window software composition accounting for a verified local CDC recording."""
import json
from pathlib import Path
import sys
from live10.livewire import Decoder

def windows(events):
    previous=None
    hist=None
    timing=None
    for e in events:
        a,b=e['a'],e['b']
        if e['code']=='19F':
            hist=(e['us'],a>>32,a&0xffffffff,b>>32,b&0xffffffff)
        elif e['code']=='1A1':
            timing=(e['us'],a,b)
        elif e['code']=='184':
            if not hist or not timing or not (hist[0]<=timing[0]<=e['us']<=hist[0]+50000):
                previous=None
                continue
            # Do not combine the independent USB counters with the original
            # statistics. They can land on different sides of a page flip.
            row=(e['us'],a,b,*hist[1:],*timing[1:])
            if previous:
                dt,submitted,copies,*rest=[v-u for v,u in zip(row,previous)]
                bins=rest[:4]
                if 0<dt<=6000000 and min(submitted,copies,*rest)>=0:
                    yield dict(start_us=previous[0],end_us=row[0],submitted=submitted,writes=copies,
                               writes_per_second=round(1e6*copies/dt,2),
                               intervals_le20_34_80_gt80=bins,includes_idle=True,
                               draw_time_us=rest[4],draw_over16ms=rest[5])
            previous=row
            hist=timing=None

def report(receipts):
    import hashlib
    r=json.loads((receipts/'result.json').read_bytes())
    m=r['stream']
    buf=(receipts/'verified-prefix.raw').read_bytes()
    if not (m['trial']==r['trial'] and m['boot_sha256']==r['sha256'] and
            hashlib.sha256(buf).hexdigest()==m['sha256']):
        raise ValueError('Recording differs from receipt')
    decoder=Decoder(r['trial'])
    rows=list(windows(e for frame in decoder.feed(buf) for e in frame['events']))
    if decoder.buf or decoder.frames!=m['frames'] or decoder.events!=m['events'] or decoder.lost or decoder.start_frame or decoder.skipped:
        raise ValueError('Missing or incomplete frame in interval')
    return dict(profile=r['profile'],trial=r['trial'],stream_closed=decoder.closed,interval_only=True,
                hardware_refresh_hz=None,windows=rows)

if __name__=='__main__':
    print(json.dumps(report(Path(sys.argv[1])),indent=2))
