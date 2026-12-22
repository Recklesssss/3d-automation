"""Create editable captions, encode the rendered frames and verify the result."""
from pathlib import Path
import json
import subprocess

ROOT=Path(__file__).resolve().parents[2]
OUT=ROOT/"build_output"/"numa_short"
FPS=24
COUNT=1036
# Times follow the supplied narration and its local transcription.
CUES=[
 (0,2.28,r"The guy who accidentally\Nconquered the internet."),
 (2.98,4.44,"Imagine being so bored"),
 (4.44,6.66,r"that you accidentally become\Nan internet legend."),
 (7.82,10.66,r"In 2004, Gary Brolsma\Nsat in his bedroom,"),
 (10.66,12.25,"turned on a webcam"),
 (12.25,14.16,r"and started aggressively\Nlip syncing"),
 (14.16,15.62,"to a Romanian pop song."),
 (16.56,18.10,"No production team,"),
 (18.10,19.76,"no choreography, no damn plan."),
 (20.76,22.60,"Just one guy, a computer chair,"),
 (23.20,25.20,r"and enough confidence to\Nmake professional dancers"),
 (25.20,26.36,"reconsider their careers."),
 (27.22,28.28,"He uploaded it for fun."),
 (28.92,31.20,"Then, millions of people watched,"),
 (31.60,33.15,"copied his moves,"),
 (33.15,35.34,r"and turned him into one of\Nthe internet's first viral stars."),
 (36.36,36.90,"The lesson?"),
 (37.84,38.98,"Stop waiting until you're impressive."),
 (39.74,41.20,"Sometimes, you just need"),
 (41.20,42.24,"to be ridiculous enough"),
 (42.24,43.16,"to press record."),
]
def stamp(t):
    cs=round(t*100)
    return f"{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}"
header="""[Script Info]
ScriptType: v4.00+
PlayResX: 720
PlayResY: 1280
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Caption,Arial,43,&H00FFFFFF,&H000000FF,&H00211C17,&H80100C08,-1,0,0,0,100,100,0,0,1,4,2,2,45,45,128,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
ass=header+"".join(f"Dialogue: 0,{stamp(a)},{stamp(b)},Caption,,0,0,0,,{s}\n" for a,b,s in CUES)
(OUT/"captions.ass").write_text(ass,encoding="utf-8")
frames=OUT/"frames"
missing=[i for i in range(1,COUNT+1) if not (frames/f"frame_{i:04d}.png").is_file()]
if missing: raise SystemExit(f"Missing {len(missing)} frames, first {missing[0]}")
cmd=["ffmpeg","-hide_banner","-y","-framerate",str(FPS),"-start_number","1",
     "-i","frames/frame_%04d.png","-i","mix.wav","-vf","ass=captions.ass",
     "-c:v","libx264","-preset","fast","-crf","19","-threads","6",
     "-pix_fmt","yuv420p","-c:a","aac","-b:a","192k","-t","43.16",
     "-movflags","+faststart","numa_short.mp4"]
with (OUT/"encode.log").open("w",encoding="utf-8") as log:
    subprocess.run(cmd,cwd=OUT,stdout=log,stderr=subprocess.STDOUT,check=True)
probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-show_streams",
     "-show_format","-of","json",str(OUT/"numa_short.mp4")],text=True))
video=next(s for s in probe["streams"] if s["codec_type"]=="video")
audio=next(s for s in probe["streams"] if s["codec_type"]=="audio")
assert (video["width"],video["height"])==(720,1280)
assert video["r_frame_rate"]=="24/1"
assert int(video["nb_frames"])==COUNT
report={
 "rendered_frames":COUNT,"video_resolution":[video["width"],video["height"]],
 "encoded_frames":int(video["nb_frames"]),
 "frame_rate":video["r_frame_rate"],"video_codec":video["codec_name"],
 "duration_seconds":float(probe["format"]["duration"]),
 "audio_codec":audio["codec_name"],"audio_sample_rate":audio["sample_rate"],
 "narration":"Supplied recording, full duration retained",
 "music":"Original synthesized electronic backing and effects",
 "captions":"Burned in, with editable captions.ass alongside",
 "render_engine":"Blender Workbench, material-color studio shading",
 "limitations":["The registry executor does not dispatch the stylized character capability. The deterministic Blender script calls the library directly and constructs the scene and poses.",
                "Rigid segmented library limbs can show seams at extreme poses.",
                "Mouth movement is rhythmic and approximate, without phoneme alignment.",
                "Video captions are added during encoding and are supplied separately from the Blender scene."]}
(OUT/"diagnostics.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
print(json.dumps(report,indent=2))
