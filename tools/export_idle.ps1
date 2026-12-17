# Windows PowerShell 7. Exports from immutable generation sources.
$ErrorActionPreference = "Stop"
$root = Join-Path $PSScriptRoot "../assets/pet_v3"
$rig = Join-Path $root "idle"
Add-Type -AssemblyName System.Drawing.Common
if (-not ("IdleAtlas" -as [type])) {
    Add-Type -ReferencedAssemblies System.Drawing.Common,System.Drawing.Primitives,System.Private.Windows.Core,System.Private.Windows.GdiPlus -Path "$PSScriptRoot/IdleAtlas.cs"
}
New-Item -ItemType Directory -Force "$rig/layers" | Out-Null
foreach ($name in 'head','forelock','bow') {
    [IdleAtlas]::Split("$rig/masters/head.png","$rig/layers",$name)
}
foreach ($name in 'fall-l','fall-r') {
    [IdleAtlas]::Split("$rig/masters/hair.png","$rig/layers",$name)
}
foreach ($name in 'torso','upper-l','upper-r','sleeve-l','sleeve-r','hand-l','hand-r','leg-l','leg-r','boot-l','boot-r') {
    [IdleAtlas]::Split("$rig/masters/body.png","$rig/layers",$name)
}
[IdleAtlas]::Split("$rig/masters/turn.png","$rig/proofs","turnaround")
[IdleAtlas]::Split("$root/parts/sclera-lashes.png","$rig/layers","liner")
