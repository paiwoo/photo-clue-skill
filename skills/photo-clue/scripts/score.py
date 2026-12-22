"""Original, locally synthesized score and picture cues. Standard library only."""
from array import array
from functools import lru_cache
from math import exp, sin, pi, sqrt, tanh
import random
import sys
import wave

RATE = 24000
TAU = 2*pi


@lru_cache(maxsize=80)
def voice(key, kind):
    hz = 440 * 2**((key-69)/12)
    duration, attack, decay = {
        'key': (2.25,.008,.50), 'pad': (4.6,.54,3.6), 'tap': (.12,.001,.018),
        'glass': (1.45,.004,.30), 'rise': (.41,.05,.31), 'low': (.63,.002,.105)
    }[kind]
    sound = array('f')
    noise = random.Random(key)
    x = y = 0.
    for i in range(round(duration*RATE)):
        t = i/RATE
        phase = TAU*t*hz
        env = min(1.,t/attack)*exp(-t/decay)*min(1.,(duration-t)/(.98 if kind=='pad' else .05))
        if kind=='pad':
            v = .52*sin(phase)+.32*sin(phase*1.0032)+.16*sin(phase*1.999)
        elif kind=='key':
            v = .66*sin(phase)+.21*sin(phase*2.002)+.13*sin(phase*3.008)*exp(-t*4)
        elif kind=='rise':
            x += .26*(noise.uniform(-1,1)-x)
            y += .065*(x-y)
            v = (x-y)*sin(pi*t/duration)**2
        elif kind=='tap':
            v = .55*sin(phase)+.28*sin(phase*2.1)+.17*noise.uniform(-1,1)
        elif kind=='low':
            v = sin(phase+2.6*(1-exp(-t*33)))
        else:
            v = .72*sin(phase)+.2*sin(phase*2.005)+.08*sin(phase*3.4)
        sound.append(env*v)
    return sound


def write_score(scenes, fps, wav, mode):
    length = sum(s['frames'] for s in scenes)/fps
    sample_count = round(length*RATE)
    events = []

    def place(at, key, kind, gain, pan=0):
        events.append((round(at*RATE),voice(key,kind),gain*sqrt(1-pan),gain*sqrt(1+pan)))

    if mode=='score':
        chords = [(38,45,53,64,69),(34,41,53,62,65),(41,48,57,60,67),(36,43,52,62,67)]
        bar = 0
        while bar*3.2 < length-.5:
            t = bar*3.2
            chord = chords[bar%4]
            for i,pitch in enumerate(chord[:3]):
                place(t+i*.04,pitch,'pad',.069,(-.35,.38,-.06)[i])
            for i,offset in enumerate((0,.8,1.2,2.4)):
                if t+offset>=length-.6:
                    break
                pitch = chord[((1,3,2,4),(0,2,3,2),(1,3,4,3),(0,2,3,4))[bar%4][i]]
                place(t+offset,pitch,'key',(.148,.090,.067,.061)[i],(-.15,.26,-.4,.16)[i])
                place(t+offset+.305,pitch,'key',.019,.47)
            bar+=1
        place(max(.08,length-1.45),62,'key',.13)
        place(max(.21,length-1.29),69,'glass',.047,.21)
    start = 0
    for i,s in enumerate(scenes):
        span = s['frames']/fps
        if i:
            place(start-.22,61,'rise',.115)
        place(start+.045,35 if i%2 else 38,'low',.11)
        if s.get('gallery'):
            for j in range(len(s['gallery'])):
                place(start+span*(.12+.40*j/len(s['gallery'])),76+j,'tap',.069,(-.24,.24)[j%2])
            if s.get('select'):
                place(start+span*.75,74,'glass',.069)
        if s.get('span'):
            for j in (.05,.50):
                place(start+span*j,76,'tap',.105,-.15)
                place(start+span*(j+.21),81,'glass',.05,.18)
        if s.get('wipe'):
            place(start+span*.30-.20,55,'rise',.18)
            place(start+span*.84,76,'glass',.047)
        if s.get('box'):
            place(start+span*.14,79,'tap',.093,-.22)
            place(start+span*.38-.17,50,'rise',.105)
        if s.get('trace') or s.get('other_trace'):
            place(start+span*.55,81,'glass',.039,.25)
        if s.get('points'):
            for j in range(len(s['points'])):
                place(start+span*(.63+j*.22/len(s['points'])),76+j%3,'tap',.061,-.33+j*.05)
        for j,row in enumerate(s.get('evidence',[])):
            place(start+span*(.22+.56*j/len(s['evidence'])),(76,81,83)[j],'tap',.083,j*.24-.28)
        start+=span
    with wave.open(str(wav),'wb') as file:
        file.setparams((2,2,RATE,0,'NONE','not compressed'))
        for origin in range(0,sample_count,RATE):
            n = min(RATE,sample_count-origin)
            left,right = [0.]*n,[0.]*n
            for at,sound,g1,g2 in events:
                offset = origin-at
                for j in range(max(0,-offset),min(n,len(sound)-offset)):
                    a = sound[offset+j]
                    left[j]+=a*g1
                    right[j]+=a*g2
            level = 5.15 if mode=='score' else 4.15
            pcm = array('h')
            for j in range(n):
                gain = min(1.,(sample_count-origin-j)/(.68*RATE),(origin+j)/(.045*RATE))*26600
                pcm.append(round(tanh(level*left[j])*gain))
                pcm.append(round(tanh(level*right[j])*gain))
            if sys.byteorder!='little':
                pcm.byteswap()
            file.writeframesraw(pcm.tobytes())
