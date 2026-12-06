"""Original Godot line-curtain tracks, shared by editor and exported rendering."""
from array import array
from functools import lru_cache
from pathlib import Path
import struct
import sys

EFFECTS = {'curtain_open':'开幕','curtain_close':'闭幕'}
DURATIONS = {'curtain_open':1.3,'curtain_close':1.7}


@lru_cache(maxsize=1)
def tracks():
    path=Path(__file__).with_name('curtain_motion.bin')
    if not path.is_file() and hasattr(sys,'_MEIPASS'):
        path=Path(sys._MEIPASS)/'game/hermann_studio/curtain_motion.bin'
    if path.is_file(): data=path.read_bytes()
    else:
        import renpy
        with renpy.open_file('hermann_studio/curtain_motion.bin') as source: data=source.read()
    magic,opening,closing,lines,rows=struct.unpack('<4s4H',data[:12])
    assert magic==b'PCT1' and (lines,rows)==(50,65)
    values=array('f'); values.frombytes(data[12:])
    if sys.byteorder!='little': values.byteswap()
    stride=1+lines*rows
    assert len(values)==(opening+closing)*stride
    return values,opening,closing,stride


def pose(effect,elapsed,duration,already_closed=False):
    phase=max(0.0,min(1.0,elapsed/duration))
    if effect=='curtain_close' and already_closed: phase=1.0
    return effect,phase


def geometry(effect,phase):
    if effect=='curtain_open' and phase>=1 or effect=='curtain_close' and phase<=0: return 0,[]
    values,opening,closing,stride=tracks()
    count=opening if effect=='curtain_open' else closing
    cursor=max(0,min(1,phase))*(count-1); left=int(cursor); blend=cursor-left
    base=(0 if effect=='curtain_open' else opening)*stride
    a=base+left*stride; b=base+min(left+1,count-1)*stride
    progress=values[a]+(values[b]-values[a])*blend
    result=[]; height=1280*9/21
    for line in range(50):
        start=1+line*65
        result.append([(values[a+start+row]+(values[b+start+row]-values[a+start+row])*blend,
                        (.5+(height-1)*row/64)/height) for row in range(65)])
    return progress,result


def covers(progress,lines):
    if progress<=0: return []
    if progress>=1: return [[(0,0),(1,0),(1,1),(0,1)]]
    result=[]
    for edge,line in ((0,lines[48]),(1,lines[49])):
        points=list(line); points[0]=(points[0][0],0); points[-1]=(points[-1][0],1)
        result.append(points+[(edge,1),(edge,0)])
    return result
