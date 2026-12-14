"""Deterministic MIDI and textual tracker exports of authored event rows."""
import json
import struct

MAX_TICK=0x0fffffff


def _need(ok,msg):
    if not ok: raise ValueError(msg)


def _i(v,a,b):
    return type(v) is int and a<=v<=b


def _vlq(v):
    out=[v&127]
    while v>>7:
        v>>=7
        out.append((v&127)|128)
    return bytes(reversed(out))


def _events(events,ppqn,end_tick):
    _need(_i(ppqn,1,32767) and type(events) is list and len(events)<=8192,'Invalid PPQN or event budget.')
    rows=[]; held=set(); seen=set(); last=-1; start=stop=False
    for e in events:
        _need(type(e) is dict and _i(e.get('tick'),max(0,last),MAX_TICK) and type(e.get('type')) is str,
              'Expected chronological tick events.')
        tick,kind=e['tick'],e['type']
        chan=None; fields={'tick','type'}
        if kind in ('note_on','note_off'):
            data={'channel','note'}
            _need((fields|data|{'velocity'}==e.keys() if kind=='note_on' else fields|data<=e.keys()<=fields|data|{'velocity'})
                  and _i(e['channel'],0,15) and _i(e['note'],0,127)
                  and _i(e.get('velocity',0),1 if kind=='note_on' else 0,127),'Invalid note message.')
            chan,note=e['channel'],e['note']
            key=chan,note
            if kind=='note_on':
                _need(key not in held,'Overlapping same-channel pitch; put NoteOff first.')
                held.add(key)
            else:
                _need(key in held,'NoteOff without prior NoteOn.')
                _need((tick,chan,note,'note_on') not in seen,'Equal-tick same-note NoteOff must precede NoteOn.')
                held.remove(key)
            seen.add((tick,chan,note,kind))
            raw=bytes([(0x90 if kind=='note_on' else 0x80)|chan,note,e.get('velocity',0)])
        elif kind=='program':
            _need(e.keys()==fields|{'channel','program'} and _i(e['channel'],0,15) and
                  _i(e['program'],0,127),'Invalid channel program.')
            chan=e['channel']; raw=bytes([0xc0|chan,e['program']])
        elif kind=='tempo':
            _need(e.keys()==fields|{'bpm'} and _i(e['bpm'],20,300),'Invalid tempo.')
            bpm=e['bpm']; raw=b'\xff\x51\x03'+((60000000+bpm//2)//bpm).to_bytes(3,'big')
        elif kind in ('loop_start','loop_end'):
            _need(e.keys()==fields and (not start if kind=='loop_start' else start is not False and stop is False and tick>start),
                  'Use at most one positive ordered loop interval.')
            if kind=='loop_start': start=tick
            else: stop=tick
            marker=kind.encode('ascii')
            raw=bytes((255,6,len(marker)))+marker
        else:
            raise ValueError('Unknown music event.')
        last=tick; rows.append((tick,chan,raw,dict(e)))
    _need(not held and (start is False)==(stop is False),'Unclosed note or loop marker.')
    tail=max(0,last) if end_tick is None else end_tick
    _need(_i(tail,max(0,last),MAX_TICK),'Invalid end tick.')
    return rows,tail


def midi(events,*,ppqn=96,format=0,end_tick=None):
    _need(_i(format,0,1),'Only SMF formats 0 and 1 are supported.')
    rows,tail=_events(events,ppqn,end_tick)
    groups=[rows]
    if format==1:
        channels=sorted({row[1] for row in rows if row[1] is not None})
        groups=[[row for row in rows if row[1] is None]]+[[row for row in rows if row[1]==c] for c in channels]
    chunks=[]
    for group in groups:
        track=bytearray(); previous=0
        for tick,_,raw,_ in group:
            track.extend(_vlq(tick-previous)); track.extend(raw); previous=tick
        track.extend(_vlq(tail-previous)+b'\xff\x2f\x00')
        chunks.append(b'MTrk'+struct.pack('>I',len(track))+track)
    return b'MThd'+struct.pack('>IHHH',6,format,len(chunks),ppqn)+b''.join(chunks)


def tracker(events,*,ppqn=96,end_tick=None):
    rows,tail=_events(events,ppqn,end_tick)
    header={'schema':'mossrail.music-tracker-rows/v1','ppqn':ppqn,'end_tick':tail}
    return '\n'.join(json.dumps(row,sort_keys=True,separators=(',',':'),ensure_ascii=True)
                     for row in [header,*[row[3] for row in rows]])+'\n'
