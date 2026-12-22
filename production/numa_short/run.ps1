param(
    [string]$Blender = 'C:\Program Files\Blender Foundation\Blender 5.1\blender.exe'
)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Output = Join-Path $Root 'build_output\numa_short'
Push-Location $Root
try {
    New-Item -ItemType Directory -Force $Output | Out-Null
    python production/numa_short/audio.py
    if ($LASTEXITCODE -ne 0) { throw 'Audio generation failed.' }
    & $Blender --background --factory-startup --python-exit-code 1 --python production/numa_short/build.py
    if ($LASTEXITCODE -ne 0) { throw 'Scene construction failed.' }
    & $Blender --background (Join-Path $Output 'numa_short.blend') --python-exit-code 1 --python production/numa_short/render.py *> (Join-Path $Output 'render.log')
    if ($LASTEXITCODE -ne 0) { throw 'Frame rendering failed.' }
    python production/numa_short/assemble.py
    if ($LASTEXITCODE -ne 0) { throw 'Video encoding failed.' }
    & $Blender --background (Join-Path $Output 'numa_short.blend') --python-exit-code 1 --python production/numa_short/validate_scene.py
    if ($LASTEXITCODE -ne 0) { throw 'Scene validation failed.' }
} finally {
    Pop-Location
}
