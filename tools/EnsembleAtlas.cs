using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

// Registered mattes on the original 1122 x 1402 canvas. Never rescale the art.
// All colour comes from the painted frames, including the alternate fingers.
public static class EnsembleAtlas {
    static double Ramp(double d) => Math.Max(0,Math.Min(1,d));
    static double Rect(int x,int y,int left,int top,int right,int bottom,int edge=14) =>
        Ramp(Math.Min(Math.Min(x-left,right-x),Math.Min(y-top,bottom-y))/(double)edge);

    static double Matte(string pose,string layer,int x,int y) {
        if(layer=="closed"){
            // Keep the cheeks, fingers and mouth on the master. A wave can
            // pass in front of this layer, so its hand matte is drawn last.
            switch(pose){
                case "work": return Rect(x,y,355,365,864,574);
                case "relax": return Rect(x,y,334,307,856,554);
                case "blush": return Rect(x,y,320,280,832,534);
                case "lift": return Rect(x,y,301,290,816,506);
                case "wave": return Rect(x,y,307,306,851,522);
                default: return Rect(x,y,298,292,844,518);
            }
        }
        if(layer=="tap") return Rect(x,y,295,646,662,865,16);
        if(layer=="rub") return Rect(x,y,223,365,957,786,21);
        if(layer=="wave" || layer=="middle"){
            // Keep the entire hand but leave the eyelid in the blink cel.
            double top=x<339 ? 461 : x<406 ? 476 : Math.Min(530,476+1.24*(x-406));
            if(layer=="middle") top=x<417 ? 453 : Math.Min(514,453+1.6*(x-417));
            return Rect(x,y,201,448,528,820,15)*Ramp((y-top)/9);
        }
        // Alternate legs replace the complete lower silhouette. Overlaying
        // the previous boot here would leave a second sole in free space.
        if(pose=="lift") return layer=="upper"?Ramp((828-y)/18.0):Ramp((y-786)/14.0);
        // Leave broad overlapping opaque paint at the waist. The lower cel
        // holds the feet and seat still even when the shoulders breathe.
        int seam=pose=="work"?880:pose=="sleep"?852:pose=="angry"?877:
                 pose=="prepare"?948:pose=="relax"?778:817;
        return layer=="upper"?Ramp((seam+16-y)/32.0):Ramp((y-seam+42)/14.0);
    }
    public static void Export(string src,string dest,string pose,string layer) {
        using var img=new Bitmap(src);
        if(img.Width!=1122 || img.Height!=1402) throw new ArgumentException(src);
        var rect=new Rectangle(0,0,img.Width,img.Height);
        var data=img.LockBits(rect,ImageLockMode.ReadWrite,PixelFormat.Format32bppArgb);
        var pixels=new byte[data.Stride*img.Height];
        Marshal.Copy(data.Scan0,pixels,0,pixels.Length);
        for(int y=0;y<img.Height;y++) for(int x=0;x<img.Width;x++){
            int i=y*data.Stride+4*x;
            int a=pixels[i+3];
            if(a<=16){Array.Clear(pixels,i,4); continue;}
            if(a>=242) a=255;
            pixels[i+3]=(byte)Math.Round(a*Matte(pose,layer,x,y));
            if(pixels[i+3]==0) Array.Clear(pixels,i,4);
        }
        // Drop isolated matte dust without erosion of the fine outlines.
        int stride=data.Stride;
        for(int y=1;y<img.Height-1;y++) for(int x=1;x<img.Width-1;x++){
            int i=y*stride+x*4+3;
            if(pixels[i]==0) continue;
            if(pixels[i-4]==0 && pixels[i+4]==0 &&
               pixels[i-stride-4]==0 && pixels[i-stride]==0 && pixels[i-stride+4]==0 &&
               pixels[i+stride-4]==0 && pixels[i+stride]==0 && pixels[i+stride+4]==0)
                Array.Clear(pixels,i-3,4);
        }
        Marshal.Copy(pixels,0,data.Scan0,pixels.Length);
        img.UnlockBits(data);
        img.Save(dest,ImageFormat.Png);
    }
}