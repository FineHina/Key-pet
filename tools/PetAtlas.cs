using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

// Lossless cell export from the generated atlas. No redrawing or resampling.
public static class PetAtlas {
    public static void Export(string source, string dest, Rectangle region, int threshold) {
        using var raw = new Bitmap(source);
        if (region.IsEmpty) region = new Rectangle(0,0,raw.Width,raw.Height);
        using var part = raw.Clone(region,PixelFormat.Format32bppArgb);
        var area = new Rectangle(0,0,part.Width,part.Height);
        var data = part.LockBits(area,ImageLockMode.ReadWrite,PixelFormat.Format32bppArgb);
        var pixels = new byte[data.Stride*area.Height];
        Marshal.Copy(data.Scan0,pixels,0,pixels.Length);
        // Remove near-invisible matte noise, retain antialiasing and cheek translucency.
        for (int i=0;i<pixels.Length;i+=4) {
            int a=pixels[i+3];
            if (a <= threshold) Array.Clear(pixels,i,4);
            else if (a >= 248) pixels[i+3]=255;
        }
        Marshal.Copy(pixels,0,data.Scan0,pixels.Length);
        part.UnlockBits(data);
        part.Save(dest,ImageFormat.Png);
    }
}