using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

// Matte boundaries in pixels of each full-resolution painted pose.
// Collar seams follow the underside of the chin, passing above the finger in Think.
public static class GestureAtlas {
    static int[] Delight = {340,654,400,641,416,606,435,594,459,580,478,573,530,577,
                           564,578,602,575,642,568,652,568,686,581,720,604,735,637,775,660};
    static int[] Inspect = {360,710,402,693,418,679,432,652,440,607,461,586,475,569,
                           500,584,520,596,540,605,560,613,582,621,620,629,651,634,
                           690,635,712,634,729,659,738,680,761,717};
    static int[] Think = {355,683,419,635,445,607,472,586,491,579,502,576,
                         513,564,525,556,541,550,559,545,566,546,570,550,572,565,
                         574,573,589,572,623,566,640,562,685,577,724,603,755,690};

    static double At(int[] curve,int p) {
        for (int i=2;i<curve.Length;i+=2) {
            if(p>curve[i]) continue;
            double u=Math.Max(0,(double)(p-curve[i-2])/(curve[i]-curve[i-2]));
            return curve[i-1]+u*(curve[i+1]-curve[i-1]);
        }
        return curve[curve.Length-1];
    }
    static double Clip(double x) {return Math.Max(0,Math.Min(1,x));}

    public static void Export(string source,string dest,string pose,string layer) {
        using var img=new Bitmap(source);
        if(img.Width!=1122 || img.Height!=1402) throw new ArgumentException(source);
        var data=img.LockBits(new Rectangle(0,0,img.Width,img.Height),
                              ImageLockMode.ReadWrite,PixelFormat.Format32bppArgb);
        var pixels=new byte[data.Stride*img.Height];
        Marshal.Copy(data.Scan0,pixels,0,pixels.Length);
        var jaw=pose=="inspect"?Inspect:pose=="think"?Think:Delight;
        // Split the long locks at the outermost clear channel on each
        // side. Never change channels mid-curl or cut across a boot.
        var left=pose=="inspect"?new[]{640,353,795,257,931,225,1030,300,1089,324,1110,329,1140,341,1170,366,1180,362,1210,344,1240,335,1270,310}
                :pose=="think"?new[]{620,347,723,308,916,267,1020,284,1099,337,1120,343,1150,362,1170,385,1190,396,1220,390}
                :new[]{620,347,723,308,916,267,1010,269,1040,272,1080,300,1110,360};
        var right=pose=="inspect"?new[]{655,773,815,790,1000,783,1099,802,1120,802,1150,794,1180,776,1200,734,1220,700,1230,702,1260,710,1290,740}
                 :pose=="think"?new[]{620,771,718,803,949,843,1050,845,1090,838,1120,834,1150,820,1170,803,1190,763,1220,760,1240,786}
                 :new[]{620,771,718,803,949,843,1010,831,1050,814,1080,799,1087,778,1095,777,1100,777,1130,793};
        int split=pose=="delight"?1010:1090;
        for(int x=0;x<img.Width;x++){
            double start=At(jaw,x);
            for(int y=0;y<img.Height;y++){
                int i=y*data.Stride+4*x;
                int a=pixels[i+3];
                if(a<=12) {Array.Clear(pixels,i,4); continue;}
                if(a>=248) a=255;
                double edge=Math.Min(x-At(left,y),At(right,y)-x);
                double coverage;
                double span=Clip((split-y)/60.0);
                if(layer=="blink"){
                    // Blend only within the face, never switch the silhouette.
                    int top=pose=="inspect"?322:289;
                    int bottom=pose=="inspect"?590:520;
                    coverage=Clip(Math.Min(Math.Min(x-300,892-x),Math.Min(y-top,bottom-y))/16.0);
                }else if(layer=="body"){
                    // Feather only at the collar. The finger in front of the chin stays sharp.
                    bool contact=pose=="think" && x>=494 && x<=579;
                    coverage=Clip((y-start+.5)/(contact?1:5))*(span==0?(edge>=0?1:0):Clip((edge+.5)/(1+23*span)));
                }else{
                    // Conceal the overlap in the hair behind the coat.
                    coverage=(y>=start+25 && edge>=50*span)?0:1;
                }
                pixels[i+3]=(byte)Math.Round(a*coverage);
                if(pixels[i+3]==0) Array.Clear(pixels,i,4);
            }
        }
        // Remove detached single-pixel dust without thinning fine linework.
        int stride=data.Stride;
        for(int y=1;y<img.Height-1;y++) for(int x=1;x<img.Width-1;x++){
            int i=y*stride+x*4+3;
            if(pixels[i]==0) continue;
            bool single=true;
            for(int j=i-stride;j<=i+stride;j+=stride)
                if(pixels[j-4]!=0 || pixels[j+4]!=0 || (j!=i && pixels[j]!=0)) single=false;
            if(single) Array.Clear(pixels,i-3,4);
        }
        Marshal.Copy(pixels,0,data.Scan0,pixels.Length);
        img.UnlockBits(data);
        img.Save(dest,ImageFormat.Png);
    }
}