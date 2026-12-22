"""Synthesize an original electronic backing and mix the supplied narration."""
from pathlib import Path
import wave
import shutil
import numpy as np
from scipy.signal import resample_poly, butter, sosfilt

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"build_output"/"numa_short"
OUT.mkdir(parents=True,exist_ok=True)
SOURCE=Path(r"C:\Users\Brook\Downloads\Generated Audio December 21, 2026 - 2_52PM.wav")
SR=48000
with wave.open(str(SOURCE),"rb") as w:
    rate=w.getframerate()
    assert w.getnchannels()==1 and w.getsampwidth()==2
    voice=np.frombuffer(w.readframes(w.getnframes()),dtype="<i2").astype(float)/32768
voice=resample_poly(voice,SR,rate)
n=len(voice)
music=np.zeros((n,2),dtype=float)
rng=np.random.default_rng(418)

def add(at,signal,level=1,pan=0):
    start=int(at*SR)
    if start<0 or start>=n: return
    signal=signal[:n-start]*level
    music[start:start+len(signal),0]+=signal*np.sqrt((1-pan)/2)
    music[start:start+len(signal),1]+=signal*np.sqrt((1+pan)/2)

def clock(d): return np.arange(int(d*SR))/SR
def hz(note): return 440*2**((note-69)/12)
def tone(note,d,bright=0.3):
    t=clock(d)
    p=2*np.pi*hz(note)*t
    sig=np.sin(p)+bright*np.sin(2*p)+bright*.45*np.sin(3*p)
    return sig*np.minimum(1,t/.008)*np.exp(-t/(d*.48))*np.minimum(1,(d-t)/.025)

beat=60/122
chords=[(57,60,64),(53,57,60),(60,64,67),(55,59,62)]
for b in range(int(43.16/beat)+1):
    at=b*beat
    chord=chords[(b//4)%4]
    t=clock(.24)
    kick=np.sin(2*np.pi*(48*t+42*(1-np.exp(-t*35))/35))*np.exp(-t*19)
    add(at,kick,.105)
    if b%4 in (1,3):
        t=clock(.16)
        noise=rng.normal(0,1,len(t))
        snare=(noise*.65+np.sin(2*np.pi*175*t)*.35)*np.exp(-t*27)
        add(at,snare,.034,.10)
    bass=chord[0]-12
    add(at+.02,tone(bass,beat*.75,.18),.058,-.05)
    for half in range(2):
        t=clock(.055)
        noise=sosfilt(butter(2,6500,fs=SR,btype="highpass",output="sos"),rng.normal(0,1,len(t)))
        add(at+half*beat/2,noise*np.exp(-t*65),.012,(-1)**half*.45)
    if b%2==0:
        for j,note in enumerate(chord):
            add(at+.015*j,tone(note+12,.28,.22),.014,(j-1)*.5)
    notes=(0,2,1,2,0,1,2,1)
    for half in range(2):
        if (b*2+half)%8 != 6:
            note=chord[notes[(b*2+half)%8]]+12
            add(at+half*beat/2,tone(note,.14,.2),.016,(-1)**half*.34)

# Short original interface sounds and a resolving final chord.
for at,notes in [(9.85,(76,81)),(27.22,(72,79,84)),(28.92,(79,)),
                 (31.60,(81,)),(34.30,(84,)),(42.42,(57,64,69,72))]:
    for j,note in enumerate(notes):
        add(at+j*.045,tone(note,.34,.38),.035,(j-(len(notes)-1)/2)*.16)
fade=np.minimum(1,np.arange(n)/(.06*SR))*np.minimum(1,(n-1-np.arange(n))/(.16*SR))
music*=fade[:,None]
mix=music+voice[:,None]
if np.max(np.abs(mix))>.97:
    raise RuntimeError("Mix clips; lower backing level")
def write(name,data):
    with wave.open(str(OUT/name),"wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(data,-1,1)*32767).astype("<i2").tobytes())
shutil.copyfile(SOURCE,OUT/"narration.wav")
write("music.wav",music)
write("mix.wav",mix)
print(f"Audio {n/SR:.3f}s, mix peak {np.max(np.abs(mix)):.3f}")
