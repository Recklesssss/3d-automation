# Numa short production

The build creates a fictionalized faceted cast, a directed 21-shot scene and a 43.16-second edit following the complete supplied narration.

Run `run.ps1` from PowerShell with Blender 5.1, Python, NumPy, SciPy, FFmpeg and FFprobe available. The narration source is configured in `audio.py`. Pass `-Blender` to override the executable path.

The project and output files are written to `build_output/numa_short`. Keep `narration.wav` and `music.wav` beside `numa_short.blend` for its editable audio strips. The final video uses `mix.wav` and the separately editable `captions.ass`.

The script calls the existing stylized character builder directly. Scene construction, camera cuts, quaternion poses, facial shapes and rendering use deterministic Blender Python. The general registry executor does not currently dispatch the stylized character capability, so this production does not run through its proposal and approval pipeline.

The rig uses segmented parts. Extreme gestures may show seams, and the mouth movement is rhythmic without phoneme alignment. Captions are applied during encoding and are not embedded in the Blender timeline.
