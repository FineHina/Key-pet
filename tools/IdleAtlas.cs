using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

// Cut existing painted pixels into registered layers. Seam allowances sit behind the ink.
public static class IdleAtlas {
    static double Edge(int y, params int[] points) {
        for(int i=2;i<points.Length;i+=2) {
            if(y<=points[i]) {
                double t=Math.Max(0, (double)(y-points[i-2])/(points[i]-points[i-2]));
                return points[i-1]*(1-t)+points[i+1]*t;
            }
        }
        return points[points.Length-1];
    }

    public static void Split(string source,string folder,string part) {
        using var bmp=new Bitmap(source);
        var area=new Rectangle(0,0,bmp.Width,bmp.Height);
        var data=bmp.LockBits(area,ImageLockMode.ReadWrite,PixelFormat.Format32bppArgb);
        byte[] pixels=new byte[data.Stride*bmp.Height];
        Marshal.Copy(data.Scan0,pixels,0,pixels.Length);
        for(int y=0;y<bmp.Height;y++){
            double seam=Edge(y,320,390,330,400,350,411,378,412,411,402,443,391,480,379,
                490,372,510,365,520,365,550,347,560,340,570,328,590,315,600,312,610,313,
                640,294,670,276,690,270,700,272,710,275,720,270,740,262,760,257,770,257);
            double bangL=Edge(y,387,632,435,629,500,635,575,646,646,664,705,675,
                753,674,804,662,854,639,890,608,909,578,925,543);
            double bangR=Edge(y,387,893,437,891,491,877,545,858,604,832,665,800,
                723,762,779,722,832,680,871,640,896,610,916,577,925,546);
            double bow=Edge(y,360,284,430,277,469,276,528,241,574,256,610,289,690,269,795,240);
            for(int x=0;x<bmp.Width;x++){
                int i=y*data.Stride+4*x;
                byte alpha=pixels[i+3];
                if(alpha==0) continue;
                var dx=Math.Min(x,1144-x);
                double cuff = x<572 ? Edge(dx,170,676,182,687,204,703,222,713,248,721)
                                    : Edge(dx,171,664,187,679,201,691,222,706,258,721);
                bool arm=y>=321 && y<770 && dx<seam;
                bool bowPixel=x<bow && y>345 && y<788;
                bool keep=true;
                switch(part){
                    case "torso": keep=!arm && y<824; break;
                    case "upper-l": case "upper-r":
                    case "sleeve-l": case "sleeve-r":
                    case "hand-l": case "hand-r":
                        keep=(x<572)==part.EndsWith("-l") && y>=318 && y<770 && dx<seam+3;
                        if(part.StartsWith("upper")) keep &= y<485;
                        if(part.StartsWith("sleeve")) keep &= y>=480 && y<cuff;
                        if(part.StartsWith("hand")) keep &= y>=cuff-4;
                        break;
                    case "leg-l": case "leg-r":
                        keep=(x<572)==part.EndsWith("-l") && y>=799 && (dx>395 || y>=823) && y<1054;
                        break;
                    case "boot-l": case "boot-r":
                        keep=(x<572)==part.EndsWith("-l") && y>=1051; break;
                    case "fall-l": keep=x<644; break;
                    case "fall-r": keep=x>=610; break;
                    case "bow": keep=bowPixel; break;
                    case "head": keep=!bowPixel || x>bow-10; break;
                    case "forelock": keep=y>=387 && y<925 && x>bangL && x<bangR; break;
                    case "liner": keep=pixels[i+2]<165; break;
                }
                if(!keep || alpha<=12) Array.Clear(pixels,i,4);
                else if(alpha>=248) pixels[i+3]=255;
            }
        }
        Marshal.Copy(pixels,0,data.Scan0,pixels.Length);
        bmp.UnlockBits(data);
        bmp.Save(System.IO.Path.Combine(folder,part+".png"),ImageFormat.Png);
    }
}