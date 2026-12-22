"""Create an original backing for the supplied narration."""
from pathlib import Path
import wave
import shutil
import numpy as np
from scipy.signal import resample_poly, butter, sosfilt

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"build_output"/"dance_foundation"
SOURCE=Path(r"C:\Users\Brook\Downloads\Generated Audio December 22, 2026 - 10_26AM.wav")
OUT.mkdir(parents=True,exist_ok=True)
SR=48000
with wave.open(str(SOURCE),"rb") as w:
    assert w.getnchannels()==1 and w.getsampwidth()==2
    rate=w.getframerate()
    voice=np.frombuffer(w.readframes(w.getnframes()),"<i2").astype(float)/32768
voice=resample_poly(voice,SR,rate)
n=len(voice)
music=np.zeros((n,2))
rng=np.random.default_rng(901)
def add(t,x,volume=1,pan=0):
    i=int(t*SR)
    if i<0 or i>=n: return
    x=x[:n-i]*volume
    music[i:i+len(x),0]+=x*np.sqrt((1-pan)/2)
    music[i:i+len(x),1]+=x*np.sqrt((1+pan)/2)
def time(d): return np.arange(int(SR*d))/SR
def tone(note,d):
    t=time(d)
    p=2*np.pi*440*2**((note-69)/12)*t
    return (np.sin(p)+.25*np.sin(2*p)+.10*np.sin(3*p))*np.minimum(1,t/.006)*np.exp(-t/(d*.45))
beat=60/118
chords=[(50,57,60),(53,57,60),(48,55,62),(55,59,62)]
for b in range(int(n/SR/beat)+1):
    at=b*beat
    t=time(.20)
    add(at,np.sin(2*np.pi*(48*t+38*(1-np.exp(-t*38))/38))*np.exp(-t*21),.11)
    if b%4 in (1,3):
        t=time(.15)
        add(at,rng.normal(0,1,len(t))*np.exp(-t*30),.032,.1)
    chord=chords[(b//4)%4]
    add(at+.02,tone(chord[0],beat*.75),.057)
    for k in range(2):
        t=time(.045)
        noise=sosfilt(butter(2,7000,fs=SR,btype="highpass",output="sos"),rng.normal(0,1,len(t)))
        add(at+k*beat/2,noise*np.exp(-t*70),.014,(-1)**k*.5)
        note=chord[(b*2+k+(b//2))%3]+12
        add(at+k*beat/2,tone(note,.16),.015,(-1)**k*.3)
for at in (16.8,22.8,33.5):
    t=time(.65)
    add(at,rng.normal(0,1,len(t))*np.exp(-t*5)*np.minimum(1,t/.03),.013)
add(25.5,tone(83,.12),.045)
fade=np.minimum(1,np.arange(n)/(.05*SR))*np.minimum(1,(n-1-np.arange(n))/(.2*SR))
music*=fade[:,None]
mix=music+voice[:,None]
assert np.max(np.abs(mix))<.98
def write(name,data):
    with wave.open(str(OUT/name),"wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(data,-1,1)*32767).astype("<i2").tobytes())
shutil.copyfile(SOURCE,OUT/"narration.wav")
write("music.wav",music)
write("mix.wav",mix)
print(f"Audio {n/SR:.3f}s, peak {abs(mix).max():.3f}")
