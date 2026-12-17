# PowerShell 7 on Windows. Masters are read-only inputs.
$ErrorActionPreference = "Stop"
$root = Join-Path $PSScriptRoot "../assets/pet_v3"
Add-Type -AssemblyName System.Drawing.Common
if (-not ("PetAtlas" -as [type])) {
    Add-Type -ReferencedAssemblies System.Drawing.Common,System.Drawing.Primitives,System.Private.Windows.Core,System.Private.Windows.GdiPlus -Path "$PSScriptRoot/PetAtlas.cs"
}
foreach ($name in 'idle','wave','work') {
    [PetAtlas]::Export("$root/masters/$name.png","$root/parts/$name.png",[Drawing.Rectangle]::Empty,12)
}
$cells = [ordered]@{
    'eyes' = @(0,0,768,300)
    'irises' = @(768,0,768,300)
    'sclera-lashes' = @(0,300,768,280)
    'closed' = @(768,300,768,280)
    'brows' = @(0,580,768,192)
    'brows-focus' = @(768,580,768,192)
    'mouth-rest' = @(60,800,144,192)
    'mouth-smile' = @(204,800,192,192)
    'mouth-laugh' = @(396,800,180,192)
    'mouth-o' = @(576,800,160,192)
    'blush' = @(768,772,768,252)
}
foreach ($item in $cells.GetEnumerator()) {
    $v = $item.Value
    $region = [Drawing.Rectangle]::new($v[0],$v[1],$v[2],$v[3])
    [PetAtlas]::Export("$root/masters/features.png","$root/parts/$($item.Key).png",$region,10)
}
