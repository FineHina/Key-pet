# Run in PowerShell 7. Only export registered cells from the transparent artwork.
$ErrorActionPreference='Stop'
$root=Join-Path $PSScriptRoot '../assets/pet_v4'
New-Item -ItemType Directory -Force "$root/parts" | Out-Null
Add-Type -AssemblyName System.Drawing.Common
Add-Type -ReferencedAssemblies System.Drawing.Common,System.Drawing.Primitives,System.Private.Windows.Core,System.Private.Windows.GdiPlus -Path "$PSScriptRoot/Atlas4.cs"
[Atlas4]::Build($root)