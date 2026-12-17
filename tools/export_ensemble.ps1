# Run in a fresh PowerShell 7 session to rebuild the V3.3 runtime layers.
$ErrorActionPreference = 'Stop'
$root = Join-Path $PSScriptRoot '../assets/pet_v3/ensemble'
New-Item -ItemType Directory -Force "$root/parts" | Out-Null
Add-Type -AssemblyName System.Drawing.Common
if (-not ('EnsembleAtlas' -as [type])) {
    Add-Type -ReferencedAssemblies System.Drawing.Common,System.Drawing.Primitives,System.Private.Windows.Core,System.Private.Windows.GdiPlus -Path "$PSScriptRoot/EnsembleAtlas.cs"
}
foreach ($pose in 'wave','work','blush','angry','yawn','sleep','relax','lift','prepare') {
    $master = if ($pose -in 'wave','work') { "$root/../parts" } else { "$root/masters" }
    [EnsembleAtlas]::Export("$master/$pose.png","$root/parts/$pose-upper.png",$pose,'upper')
    [EnsembleAtlas]::Export("$master/$pose.png","$root/parts/$pose-lower.png",$pose,'lower')
    if ($pose -in 'wave','work','angry','lift','blush','relax') {
        [EnsembleAtlas]::Export("$root/masters/$pose-closed.png","$root/parts/$pose-closed.png",$pose,'closed')
    }
}
[EnsembleAtlas]::Export("$root/masters/lift-kick.png","$root/parts/lift-kick.png",'lift','lower')
[EnsembleAtlas]::Export("$root/masters/relax-swing.png","$root/parts/relax-swing.png",'relax','lower')
[EnsembleAtlas]::Export("$root/masters/wave-mid.png","$root/parts/wave-middle.png",'wave','middle')
[EnsembleAtlas]::Export("$root/masters/wave-in.png","$root/parts/wave-wave.png",'wave','wave')
[EnsembleAtlas]::Export("$root/masters/work-tap.png","$root/parts/work-tap.png",'work','tap')
[EnsembleAtlas]::Export("$root/masters/yawn-ease.png","$root/parts/yawn-rub.png",'yawn','rub')