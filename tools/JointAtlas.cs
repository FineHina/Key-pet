using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Collections.Generic;
using System.Drawing.Imaging;
using System.Runtime.InteropServices;

// Source-space cut lines. These are alpha mattes only, never ink or colour.
// Coordinates follow the centre of the dark outline in the approved paintings.
public static class JointAtlas {
    const int W=1122, H=1402;
    const string Wave=@"M 274 649 C 248 596 262 600 268 584
        C 260 578 237 571 246 554 C 250 545 260 547 278 556
        C 263 541 246 519 266 514 C 276 510 283 521 299 540
        C 286 513 261 494 287 490 C 300 487 310 511 321 530
        C 316 502 301 478 325 480 C 341 479 344 508 354 532
        C 363 508 374 504 383 511 C 390 515 388 524 385 532
        C 403 530 411 548 423 575 C 449 578 455 598 458 633
        C 503 712 477 766 430 779 C 384 797 303 735 279 694
        C 271 681 269 664 274 649";
    const string Tap=@"M 359 737 C 377 713 409 698 456 696
        C 481 683 507 675 521 685 C 551 669 580 687 599 710
        C 605 721 594 726 569 710 C 586 723 578 743 553 745
        C 546 750 541 752 535 752 C 530 759 524 761 519 761
        C 535 762 545 750 552 746 C 552 769 530 797 509 805
        C 487 839 410 850 373 830 C 344 814 334 769 359 737";
    const string RubL=@"M 332 546 C 352 523 352 514 370 519
        C 378 498 407 473 438 484 C 458 490 463 505 456 517
        C 460 530 446 541 431 546 L 425 551
        C 437 556 424 579 419 593 L 426 619
        C 449 618 455 661 465 693 L 445 740
        C 426 731 394 752 359 735 C 326 720 288 700 278 681
        C 255 630 283 545 332 546";
    const string RubR=@"M 714 664 L 728 607 C 735 591 744 580 762 583
        C 751 558 752 536 770 518 L 762 483 L 767 478
        C 745 474 742 463 747 455 C 736 436 759 411 793 414
        C 811 413 824 426 833 449 C 844 439 851 452 865 477
        C 919 490 934 544 904 592 C 881 629 867 660 839 677
        C 807 698 757 717 730 724 L 714 664";
    const string RestL=@"M 506 990 C 520 926 601 913 619 963
        C 632 1023 606 1090 600 1144 C 607 1154 602 1187 599 1206
        C 602 1230 627 1279 607 1310 C 591 1338 518 1335 508 1297
        L 504 1277 C 483 1263 493 1223 500 1200 L 497 1154
        C 496 1141 499 1138 506 1137 C 500 1100 503 1045 512 1019 L 506 990";
    const string RestR=@"M 617 956 C 642 918 712 921 724 970
        C 724 1015 749 1040 754 1114 C 779 1117 774 1153 789 1178
        C 827 1201 832 1239 809 1260 C 792 1277 731 1317 710 1298
        C 690 1279 695 1249 685 1231 C 681 1207 661 1154 674 1149
        C 643 1097 637 1060 616 1009 L 617 956";
    const string AirL=@"M 458 969 C 455 934 463 921 464 917
        C 503 914 536 935 569 938 L 550 1030
        C 540 1063 518 1073 485 1141 C 506 1150 483 1174 462 1214
        C 453 1231 467 1261 443 1298 C 423 1330 365 1310 357 1276
        C 347 1232 366 1209 382 1178 C 396 1136 391 1112 415 1114
        C 419 1072 429 1050 459 1024 C 461 1000 456 986 458 969";
    const string AirR=@"M 596 937 C 632 925 657 873 704 890
        C 715 904 714 940 719 961 C 742 970 753 980 769 1002
        C 792 989 799 1030 817 1050 C 835 1062 853 1085 853 1097
        C 887 1148 815 1206 785 1173 C 771 1159 765 1141 758 1119
        C 735 1090 704 1087 713 1061 C 676 1035 645 1032 629 1003
        C 610 972 598 961 596 937";

    static GraphicsPath Trace(string path) {
        string[] words=path.Split((char[])null,StringSplitOptions.RemoveEmptyEntries);
        int i=1;
        PointF Point() => new PointF(int.Parse(words[i++]),int.Parse(words[i++]));
        var prev=Point();
        var line=new GraphicsPath();
        while(i<words.Length) {
            var op=words[i++];
            var a=Point();
            if(op=="C"){
                var b=Point(); var c=Point();
                line.AddBezier(prev,a,b,c);
                prev=c;
            }else{
                line.AddLine(prev,a);
                prev=a;
            }
        }
        line.CloseFigure();
        return line;
    }

    static byte[] Read(Bitmap img){
        if(img.Width!=W || img.Height!=H) throw new ArgumentException("Wrong art board");
        var d=img.LockBits(new Rectangle(0,0,W,H),ImageLockMode.ReadOnly,PixelFormat.Format32bppArgb);
        var p=new byte[W*H*4];
        Marshal.Copy(d.Scan0,p,0,p.Length);
        img.UnlockBits(d);
        return p;
    }

    static void Save(byte[] p,string dest) {
        using var img=new Bitmap(W,H,PixelFormat.Format32bppArgb);
        var d=img.LockBits(new Rectangle(0,0,W,H),ImageLockMode.WriteOnly,PixelFormat.Format32bppArgb);
        Marshal.Copy(p,0,d.Scan0,p.Length);
        img.UnlockBits(d);
        img.Save(dest,ImageFormat.Png);
    }

    // Resample each clockwise cut and fit to nearby ink. Only the matte
    // moves. Never resample or repaint the original line work.
    static PointF[] Fit(string cut,byte[] source) {
        using var path=Trace(cut);
        path.Flatten(null,.14f);
        var points=path.PathPoints;
        var samples=new List<PointF>();
        for(int i=0;i<points.Length;i++) {
            var a=points[i]; var b=points[(i+1)%points.Length];
            float x=b.X-a.X,y=b.Y-a.Y;
            int count=(int)Math.Ceiling(Math.Sqrt(x*x+y*y));
            for(int j=0;j<count;j++)
                samples.Add(new PointF(a.X+j*x/count,a.Y+j*y/count));
        }
        int n=samples.Count;
        var shift=new PointF[n];
        for(int j=0;j<n;j++){
            var s=samples[j]; var a=samples[(j+n-3)%n]; var b=samples[(j+3)%n];
            float x=b.Y-a.Y,y=a.X-b.X;
            float length=(float)Math.Sqrt(x*x+y*y);
            if(length<1) continue;
            x/=length; y/=length;
            bool Ink(float step){
                int i=4*((int)(s.Y+y*step)*W+(int)(s.X+x*step));
                return source[i+3]>90 && source[i+1]<34 && source[i+2]<78;
            }
            float best=0;
            for(float d=0;d<=7;d+=.5f){
                if(Ink(-d)){best=-d;break;}
                if(Ink(d)){best=d;break;}
            }
            if(!Ink(best)) continue;
            float end=best;
            while(end<12 && Ink(end)) end+=.5f;
            if(end>=12) end=0;
            if((cut==RubL && s.Y<505) || (cut==RubR && s.Y<441))
                end=Math.Min(end,2);
            else end=Math.Min(end,4.6f);
            shift[j]=new PointF((end-.98f)*x,(end-.98f)*y);
        }
        var result=samples.ToArray();
        for(int j=0;j<n;j++) {
            for(int k=-6;k<=6;k++){
                float w=(7-Math.Abs(k))/49f;
                var d=shift[(j+n+k)%n];
                result[j].X+=w*d.X; result[j].Y+=w*d.Y;
            }
        }
        return result;
    }

    static byte[] Mask(string cut,byte[] source) {
        using var path=new GraphicsPath();
        path.AddPolygon(Fit(cut,source));
        using var img=new Bitmap(W,H);
        using(var g=Graphics.FromImage(img)){
            g.SmoothingMode=SmoothingMode.AntiAlias;
            g.FillPath(Brushes.White,path);
        }
        return Read(img);
    }

    static double Clamp(double x)=>Math.Min(1,Math.Max(0,x));

    static void Limb(string src,string dest,string cut) {
        using var image=new Bitmap(src);
        var p=Read(image);
        var matte=Mask(cut,p);
        for(int i=0;i<p.Length;i+=4) {
            int a=p[i+3],m=matte[i+3];
            if(m==0 || a<16) { Array.Clear(p,i,4); continue; }
            if(cut==AirL || cut==AirR){
                int y=i/(4*W);
                // Round off the concealed ends so the seam follows the knee.
                double x=i/4%W;
                double dx=(x-(cut==AirL?508:669))/54.0;
                double start=cut==AirL?1008+3*Math.Min(dx*dx,1.0):
                    993-32*Clamp((x-642)/80.0);
                m=(int)(m*Clamp((y-start+9)/5.0));
            }
            p[i+3]=(byte)((m*(a>=240?255:a)+127)/255);
        }
        Save(p,dest);
    }

    // Restore the fixed clothing in front of the thigh pivots; keep the
    // original knees and let the shin turn below the turquoise stripe.
    static void Cover(string src,string dest,bool seated) {
        using var img=new Bitmap(src);
        var p=Read(img);

        for(int y=0;y<H;y++) for(int x=0;x<W;x++){
            int i=(y*W+x)*4;
            double m;
            if(seated) {
                m=Clamp((y-811)/32.0)*Clamp((1019-y)/23.0)*Clamp(Math.Min(x-422,768-x)/16.0);
            }else{
                double dx=(x-(x<580?508:670))/54.0;
                double end=x<580?1034-12*Math.Min(dx*dx,1.0):
                    1011-42*Clamp((x-654)/71.0);
                m=Clamp((y-827)/31.0)*Clamp((end-y)/6.0)*Clamp(Math.Min(x-424,745-x)/18.0);
            }
            p[i+3]=(byte)Math.Round(m*(p[i+3]>242?255:p[i+3]));
            if(p[i+3]==0)Array.Clear(p,i,4);
        }
        Save(p,dest);
    }

    static void Detail(string src,string dest,string mode) {
        using var img=new Bitmap(src);
        var p=Read(img);
        for(int y=0;y<H;y++) for(int x=0;x<W;x++){
            int i=(y*W+x)*4;
            double strength;
            if(mode=="mouth"){
                strength=Clamp((y-490)/10.0)*Clamp((574-y)/6.0)*
                         Clamp((x-564)/14.0)*Clamp((653-x)/12.0);
            }else if(mode=="wave"){
                // Trim the original fingertips from the blink plate.
                strength=Clamp((y-308)/12.0)*Clamp((515-y)/12.0)*
                         Clamp((x-312)/12.0)*Clamp((842-x)/12.0);
                if(x<387) strength*=Clamp((473-y)/9.0);
            }else if(mode=="yawn"){
                // Hold both striped shoulder seams in front of the sleeve roots.
                double left=465-.40*(y-699);
                double right=723+.40*(y-701);
                strength=Clamp((y-650)/36.0)*Clamp((776-y)/18.0)*
                         Clamp((x-left+4)/5.0)*Clamp((right-x+4)/6.0);
            }else{
                double end=x<420 ? 744-(x-365)*.65 : Math.Max(671,708-(x-420)*.53);
                strength=Clamp((y-553)/35.0)*Clamp((end-y)/9.0)*
                         Clamp((x-284)/28.0)*Clamp((540-x)/25.0);
            }
            p[i+3]=(byte)Math.Round(strength*(p[i+3]>242?255:p[i+3]));
            if(p[i+3]==0)Array.Clear(p,i,4);
        }
        Save(p,dest);
    }

    public static void Build(string root) {
        string dir=root+"/parts/", baseArt=root+"/../ensemble/masters/";
        Detail(baseArt+"yawn-ease.png",dir+"yawn-mouth.png","mouth");
        Detail(baseArt+"wave-closed.png",dir+"wave-closed.png","wave");
        Detail(baseArt+"yawn.png",dir+"yawn-front.png","yawn");
        Detail(root+"/../parts/work.png",dir+"work-shoulder.png","work");
        Cover(baseArt+"relax.png",dir+"relax-front.png",true);
        Cover(baseArt+"lift.png",dir+"lift-front.png",false);
        Limb(root+"/../parts/wave.png",dir+"wave-arm.png",Wave);
        Limb(root+"/../parts/work.png",dir+"work-arm.png",Tap);
        Limb(baseArt+"yawn.png",dir+"yawn-left.png",RubL);
        Limb(baseArt+"yawn.png",dir+"yawn-right.png",RubR);
        Limb(baseArt+"relax.png",dir+"relax-left.png",RestL);
        Limb(baseArt+"relax.png",dir+"relax-right.png",RestR);
        Limb(baseArt+"lift.png",dir+"lift-left.png",AirL);
        Limb(baseArt+"lift.png",dir+"lift-right.png",AirR);
    }
}