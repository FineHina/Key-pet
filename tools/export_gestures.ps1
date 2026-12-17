# Export registered matte layers from the approved .png masters, PowerShell 7.
$ErrorActionPreference = "Stop"
$dir = Join-Path $PSScriptRoot "../assets/pet_v3/gestures"
New-Item -ItemType Directory -Force "$dir/parts" | Out-Null
Add-Type -AssemblyName System.Drawing.Common
if (-not ("GestureAtlas" -as [type])) {
    Add-Type -ReferencedAssemblies System.Drawing.Common,System.Drawing.Primitives,System.Private.Windows.Core,System.Private.Windows.GdiPlus -Path "$PSScriptRoot/GestureAtlas.cs"
}
foreach ($pose in 'delight','inspect','think') {
    foreach ($part in 'head','body') {
        [GestureAtlas]::Export("$dir/masters/$pose.png","$dir/parts/$pose-$part.png",$pose,$part)
    }
    if ($pose -ne 'delight') {
        [GestureAtlas]::Export("$dir/masters/$pose-blink.png","$dir/parts/$pose-blink.png",$pose,'blink')
    }
}
