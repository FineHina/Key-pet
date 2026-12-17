using System;
using System.Drawing;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;
using System.IO;

// Retain the original coordinates of the cels. No resampling or recolouring.
public static class Atlas4 {
    static void Sheet(string root,string name,string keys,int cols,int[] cuts){
        using var src=new Bitmap(root+"/masters/"+name+".png");
        string[] names=keys.Split(' ');
        if(names.Length!=cols*(cuts.Length-1) || src.Height!=cuts[^1]) throw new ArgumentException(name);
        for(int n=0;n<names.Length;n++){
            int row=n/cols,col=n%cols;
            int x=col*src.Width/cols, w=(col+1)*src.Width/cols-x;
            int y=cuts[row],h=cuts[row+1]-y;
            var region=new Rectangle(x,y,w,h);
            using var part=src.Clone(region,PixelFormat.Format32bppArgb);
            var data=part.LockBits(new Rectangle(0,0,w,h),ImageLockMode.ReadWrite,PixelFormat.Format32bppArgb);
            byte[] raw=new byte[h*data.Stride];
            Marshal.Copy(data.Scan0,raw,0,raw.Length);
            int count=0;
            for(int i=0;i<raw.Length;i+=4){
                if(raw[i+3]<19) Array.Clear(raw,i,4);
                else if(raw[i+3]>237) {raw[i+3]=255;count++;}
            }
            if(count<150)throw new ArgumentException("Empty: "+names[n]);
            Marshal.Copy(raw,0,data.Scan0,raw.Length);
            part.UnlockBits(data);
            part.Save(root+"/parts/"+names[n]+".png",ImageFormat.Png);
        }
    }
    static void Separate(string root,string key,int seam){
        string file=root+"/parts/"+key;
        foreach(bool upper in new[]{true,false}){
            using var bmp=new Bitmap(file+".png");
            var region=new Rectangle(0,0,bmp.Width,bmp.Height);
            var data=bmp.LockBits(region,ImageLockMode.ReadWrite,PixelFormat.Format32bppArgb);
            byte[] raw=new byte[data.Stride*bmp.Height];
            Marshal.Copy(data.Scan0,raw,0,raw.Length);
            for(int y=0;y<bmp.Height;y++){
                double w=Math.Clamp(1+(upper?seam-y:y-seam)/12.0,0,1);
                for(int i=y*data.Stride+3;i<(y+1)*data.Stride;i+=4)
                    raw[i]=(byte)Math.Round(raw[i]*w);
            }
            Marshal.Copy(raw,0,data.Scan0,raw.Length);
            bmp.UnlockBits(data);
            bmp.Save(file+(upper?"-top":"-base")+".png",ImageFormat.Png);
        }
    }
    public static void Build(string root){
        // The small feathered skin underlay comes from the clean ImageGen
        // face plate. Use it only under the speaking mouth of painted poses.
        using var src=new Bitmap(root+"/../pet_v3/life/masters/under-fringe.png");
        using var patch=src.Clone(new Rectangle(680,689,128,128),PixelFormat.Format32bppArgb);
        for(int y=0;y<128;y++)for(int x=0;x<128;x++){
            double d=Math.Sqrt((x-64)*(x-64)+(y-64)*(y-64));
            patch.SetPixel(x,y,Color.FromArgb((int)Math.Clamp((63-d)*11,0,255),patch.GetPixel(x,y)));
        }
        patch.Save(root+"/parts/skin.png",ImageFormat.Png);
        int[] rows={0,512,1024};
        Sheet(root,"features","soft pout frown pleased oo ah ee laugh joy squeezed tear sweat vein alert query sparkle",4,new[]{0,310,624,940,1254});
        Sheet(root,"props","cake fork tea gift book notice heart note check",3,new[]{0,361,686,1024});
        Sheet(root,"grips","fist palm point grasp salute bite",3,rows);
        Sheet(root,"pass","raise gather bend sit tablet wake",3,rows);
        Sheet(root,"stride","turn forward cross stride sprint rear",3,rows);
        Sheet(root,"between","side plant knee short push fly",3,rows);
        Sheet(root,"step","ready opposite passing contact run back",3,rows);
        Sheet(root,"rest","knees desk rubbing story drowsy stretch",3,new[]{0,494,1024});
        Separate(root,"desk",274); Separate(root,"rubbing",272);
        Separate(root,"knees",252); Separate(root,"drowsy",280);
        Separate(root,"story",266); Separate(root,"stretch",311);
    }
}