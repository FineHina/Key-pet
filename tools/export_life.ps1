# Run in a fresh PowerShell 7 process. Never overwrite the older atlases.
$ErrorActionPreference = 'Stop'
$root = Join-Path $PSScriptRoot '../assets/pet_v3'
New-Item -ItemType Directory -Force "$root/life/parts" | Out-Null
Add-Type -AssemblyName System.Drawing.Common
Add-Type -ReferencedAssemblies System.Drawing.Common,System.Drawing.Primitives,System.Private.Windows.Core,System.Private.Windows.GdiPlus -Path "$PSScriptRoot/LifeAtlas.cs"
[LifeAtlas]::Build($root)