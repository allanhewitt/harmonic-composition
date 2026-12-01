"""A small standard MIDI file reader, enough to measure what the exporters write (and most files from a DAW).

It has no dependency beyond the standard library, and it reads the bytes themselves, so a check made with it is a check
of the delivered file, not of the generator's own notes. Format 0 and 1 files, running status, tempo, meter, track names
and markers are understood; sysex and unknown meta events are skipped.

    read(bytes) -> dict(ppq, tempo_bpm, meter, end_tick, markers, tracks)
    each track: dict(name, channels, notes) with notes = [(start, end, pitch, velocity, channel)] sorted by start
"""
import struct

VERSION = '0.1.0'


def _vlq(data, i):
    n = 0
    while True:
        b = data[i]
        i += 1
        n = (n << 7) | (b & 0x7F)
        if not b & 0x80:
            return n, i


def read(data):
    if data[:4] != b'MThd':
        raise ValueError('Not a MIDI file (no MThd header).')
    hlen, fmt, ntrk, div = struct.unpack('>IHHH', data[4:14])
    if div & 0x8000:
        raise ValueError('SMPTE time division is not supported.')
    i = 8 + hlen
    out = dict(format=fmt, ppq=div, tempo_bpm=None, meter=None, markers=[], tracks=[], end_tick=0)
    for _ in range(ntrk):
        if data[i:i + 4] != b'MTrk':
            raise ValueError('Track chunk expected.')
        (length,) = struct.unpack('>I', data[i + 4:i + 8])
        out_track = _track(data[i + 8:i + 8 + length], out)
        out['tracks'].append(out_track)
        out['end_tick'] = max(out['end_tick'], out_track['end_tick'])
        i += 8 + length
    return out


def _track(body, top):
    i, tick, status = 0, 0, None
    name, notes, channels, open_ = '', [], set(), {}
    end = 0
    while i < len(body):
        delta, i = _vlq(body, i)
        tick += delta
        b = body[i]
        if b == 0xFF:                                   # meta event
            kind = body[i + 1]
            n, j = _vlq(body, i + 2)
            payload = body[j:j + n]
            i = j + n
            if kind == 0x03 and not name:
                name = payload.decode('utf-8', 'replace')
            elif kind == 0x51 and top['tempo_bpm'] is None and n == 3:
                top['tempo_bpm'] = 60_000_000 / int.from_bytes(payload, 'big')     # crotchets per minute
            elif kind == 0x58 and top['meter'] is None and n >= 2:
                top['meter'] = (payload[0], 1 << payload[1])
            elif kind == 0x06:
                top['markers'].append((tick, payload.decode('utf-8', 'replace')))
            elif kind == 0x2F:
                end = tick
            continue
        if b in (0xF0, 0xF7):                           # sysex
            n, j = _vlq(body, i + 1)
            i = j + n
            continue
        if b & 0x80:
            status = b
            i += 1
        elif status is None:
            raise ValueError('Running status without a status byte.')
        hi, ch = status & 0xF0, status & 0x0F
        if hi in (0xC0, 0xD0):                          # one data byte
            i += 1
            continue
        d1, d2 = body[i], body[i + 1]
        i += 2
        if hi == 0x90 and d2 > 0:
            channels.add(ch)
            open_.setdefault((ch, d1), []).append((tick, d2))
        elif hi == 0x80 or (hi == 0x90 and d2 == 0):
            stack = open_.get((ch, d1))
            if stack:
                start, vel = stack.pop(0)
                notes.append((start, tick, d1, vel, ch))
    for (ch, pitch), stack in open_.items():            # notes still sounding at the end of the track
        for start, vel in stack:
            notes.append((start, max(end, start + 1), pitch, vel, ch))
    notes.sort()
    return dict(name=name, channels=sorted(channels), notes=notes, end_tick=max(end, tick))
