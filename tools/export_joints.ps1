# Rebuild in a fresh PowerShell 7 session, keeping all V3.3 files intact.
$ErrorActionPreference='Stop'
$root = Join-Path $PSScriptRoot '../assets/pet_v3/joints'
New-Item -ItemType Directory -Force "$root/parts" | Out-Null
Add-Type -AssemblyName System.Drawing.Common
foreach ($name in 'EnsembleAtlas','JointAtlas') {
    if (-not ($name -as [type])) {
        Add-Type -ReferencedAssemblies System.Collections,System.Drawing.Common,System.Drawing.Primitives,System.Private.Windows.Core,System.Private.Windows.GdiPlus -Path "$PSScriptRoot/$name.cs"
    }
}
foreach ($key in 'wave','work','yawn','lift','relax') {
    $layer = if ($key -in 'lift','relax') {'lower'} else {'upper'}
    [EnsembleAtlas]::Export("$root/masters/$key.png","$root/parts/$key-$layer.png",$key,$layer)
}
[JointAtlas]::Build($root)