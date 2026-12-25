param(
    [string]$Blender = 'C:\Program Files\Blender Foundation\Blender 5.1\blender.exe',
    [switch]$Preview,
    [switch]$Render
)
$ErrorActionPreference = 'Stop'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Output = Join-Path $Root 'build_output\trinity_short'
$BuildScript = Join-Path $PSScriptRoot 'build.py'
$ValidateScript = Join-Path $PSScriptRoot 'validate_scene.py'
$RenderScript = Join-Path $PSScriptRoot 'render.py'
$BlendFile = Join-Path $Output 'trinity_short.blend'

if (-not (Test-Path $Blender)) {
    throw "Blender executable not found: $Blender. Pass -Blender with the Blender 5.1 executable path."
}
Push-Location $Root
try {
    New-Item -ItemType Directory -Force $Output | Out-Null
    if ($Preview) { $env:TRINITY_PREVIEW = '1' }
    & $Blender --background --factory-startup --python-exit-code 1 --python $BuildScript
    if ($LASTEXITCODE -ne 0) { throw 'Trinity scene construction failed.' }
    if (-not (Test-Path $BlendFile)) { throw "Expected editable scene was not created: $BlendFile" }
    & $Blender --background $BlendFile --python-exit-code 1 --python $ValidateScript
    if ($LASTEXITCODE -ne 0) { throw 'Trinity scene validation failed.' }
    if ($Render) {
        & $Blender --background $BlendFile --python-exit-code 1 --python $RenderScript *> (Join-Path $Output 'render.log')
        if ($LASTEXITCODE -ne 0) { throw 'Trinity video render failed.' }
    }
    Write-Host "Trinity project ready: $BlendFile"
    if ($Render) { Write-Host "Silent preview render: $(Join-Path $Output 'trinity_short.mp4')" }
} finally {
    Remove-Item Env:TRINITY_PREVIEW -ErrorAction SilentlyContinue
    Pop-Location
}
