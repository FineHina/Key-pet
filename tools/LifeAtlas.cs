using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.IO;

// Separate the inked locks, coat and lower hair in their native source space.
// Two overlapping mattes at a joint keep the unpainted underside hidden.
public static class LifeAtlas {
    static double Ramp(double v) => Math.Clamp(v,0,1);
    static byte[] Read(string path,int w,int h) {
        using var bmp=new Bitmap(path);
        if(bmp.Width!=w || bmp.Height!=h) throw new ArgumentException(path);
        var data=bmp.LockBits(new Rectangle(0,0,w,h),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
        byte[] raw=new byte[w*h*4];
        Marshal.Copy(data.Scan0,raw,0,raw.Length);
        bmp.UnlockBits(data);
        return raw;
    }
    static void Save(string file,int w,int h,byte[] raw) {
        using var bmp=new Bitmap(w,h,PixelFormat.Format32bppArgb);
        var data=bmp.LockBits(new Rectangle(0,0,w,h),ImageLockMode.WriteOnly,PixelFormat.Format32bppArgb);
        Marshal.Copy(raw,0,data.Scan0,raw.Length);
        bmp.UnlockBits(data);
        bmp.Save(file+".png",ImageFormat.Png);
    }
    static void Copy(byte[] src,byte[] dst,int i,double f) {
        if(f<=0 || src[i+3]==0) return;
        Buffer.BlockCopy(src,i,dst,i,3);
        dst[i+3]=(byte)Math.Round(src[i+3]*Math.Min(f,1));
    }
    // Signed distance from the overlapping seam on each side, in pixels.
    delegate double Edge(int x,int y,bool left);
    static void Split(string path,byte[] src,int w,int h,Edge edge,double overlap) {
        var core=new byte[src.Length];
        var left=new byte[src.Length];
        var right=new byte[src.Length];
        for(int y=0,i=0;y<h;y++) for(int x=0;x<w;x++,i+=4) {
            if(src[i+3]==0) continue;
            bool l=x<w/2;
            double d=edge(x,y,l)/overlap;
            Copy(src,core,i,1-d);
            Copy(src,l?left:right,i,1+d);
        }
        Save(path,w,h,core);
        Save(path+"-l",w,h,left);
        Save(path+"-r",w,h,right);
    }
    // Pairs of measured outer ink boundaries on the original central lock.
    static readonly int[,] Fringe={
        {380,628,893},{420,628,893},{440,629,891},{460,631,889},
        {480,633,885},{500,636,880},{520,640,875},{540,644,869},
        {560,649,862},{580,654,854},{600,659,846},{620,664,837},
        {640,669,827},{660,673,817},{680,676,805},{700,678,793},
        {720,679,780},{740,678,767},{760,675,752},{780,669,737},
        {800,662,721},{820,654,705},{840,644,687},{860,631,668},
        {880,615,647},{890,604,635},{900,593,622},{905,586,615},
        {910,578,608},{915,568,600},{920,555,591},{925,537,581},
        {930,545,573},{934,555,560}};
    static void Head(string root,string dest) {
        const int w=1448,h=1086;
        var head=Read(root+"/idle/layers/head.png",w,h);
        var skin=Read(root+"/life/masters/under-fringe.png",w,h);
        var fringe=new byte[head.Length];
        int row=1;
        for(int y=380;y<=934;y++){
            while(y>Fringe[row,0]) row++;
            double t=(double)(y-Fringe[row-1,0])/(Fringe[row,0]-Fringe[row-1,0]);
            double At(int c)=>Fringe[row-1,c]*(1-t)+Fringe[row,c]*t;
            double a=At(1), b=At(2);
            for(int x=502;x<917;x++){
                int i=(y*w+x)*4;
                double d=Math.Min(x-a,b-x);
                Copy(head,fringe,i,(d+1.5)*.76*Ramp((y-380)/28.0));
                // Keep the original hairline, side wisps and perimeter intact.
                double cover=Ramp((y-428)/28.0)*Ramp((d+Math.Min(22,(y-429)*.22))/7);
                if(y>900) cover*=Ramp((x-535)/30.0);
                for(int c=0;c<4;c++) head[i+c]=(byte)Math.Round(head[i+c]*(1-cover)+skin[i+c]*cover);
            }
        }
        Save(dest+"fringe",w,h,fringe);
        Split(dest+"head",head,w,h,(x,y,l)=>Math.Min(y-900,(l?473-x:x-1003)+Math.Clamp((y-934)*3,0,121)),14);
    }
    public static void Build(string root) {
        string dest=root+"/life/parts/";
        Head(root,dest);
        Split(dest+"coat",Read(root+"/idle/layers/torso.png",1145,1374),1145,1374,
            (x,y,l)=>Math.Min(y-550,(l?460-x:x-692)-.16*(y-545)),16);
        void Hair(string key,int top,int left,int right,string source="ensemble") {
            bool gesture=source=="gestures";
            string file=root+"/"+source+"/parts/"+key+(gesture?"-head.png":"-lower.png");
            Split(dest+key,Read(file,1122,1402),1122,1402,
                (x,y,l)=>Math.Min(y-top,(l?left-x:x-right) + (key=="lift"?Math.Clamp((y-930)*.65,0,l?67:0):0)),gesture?24:17);
        }
        Hair("wave",821,303,916);
        Hair("yawn",821,303,846);
        Hair("angry",881,283,844);
        Hair("blush",821,309,839);
        Hair("work",884,232,871);
        Hair("sleep",856,222,887);
        Hair("relax",782,214,884,"joints");
        Hair("lift",832,204,930,"joints");
        Hair("prepare",952,280,854);
        Hair("delight",607,374,767,"gestures");
        Hair("inspect",634,343,849,"gestures");
        Hair("think",595,351,819,"gestures");
    }
}