"""Decode every frame and compare compressed packet hashes across the slow pair."""
import subprocess as sp, json,hashlib
from pathlib import Path
import sys
s=Path(sys.argv[1]).resolve()
assert (s/'normal.mp4').is_file()
def probe(p):
    return json.loads(sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-count_frames','-show_entries','stream=nb_read_frames,avg_frame_rate,duration,width,height','-of','json',str(p)]))['streams'][0]
def packets(p):
    info=sp.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_packets','-show_entries','packet=data_hash','-show_data_hash','sha256','-of','csv=p=0',str(p)])
    assert info.count(b'SHA256:')==480
    return hashlib.sha256(info).hexdigest()
result={}
for p in sorted(s.rglob('*.mp4')):
    m=probe(p)
    slow='slow' in p.stem
    hist=p.name=='history.mp4'
    assert int(m['nb_read_frames'])==(96 if hist else 480)
    assert m['avg_frame_rate']==('24/1' if slow or hist else '120/1')
    assert abs(float(m['duration'])-(20 if slow else 4))<.00001
    if not hist:
        m['packet_digest']=packets(p)
        if slow:assert packets(p.with_name('normal.mp4' if p.stem=='slow' else 'compare.mp4'))==m['packet_digest']
    result[p.relative_to(s).as_posix()]=dict(m,sha256=hashlib.sha256(p.read_bytes()).hexdigest())
print(json.dumps(result,indent=2)+'\n')
