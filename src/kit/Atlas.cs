// Render the selected local typeface without a window. Keep text antialiasing in the alpha channel.
using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

static class Atlas {
    static void Page(GlyphTypeface face,string text,int em,int columns,string path) {
        int padding=em>32?3:2, cell=em+2*padding, side=columns*cell;
        var visual=new DrawingVisual();
        TextOptions.SetTextRenderingMode(visual,TextRenderingMode.Grayscale);
        TextOptions.SetTextHintingMode(visual,TextHintingMode.Fixed);
        TextOptions.SetTextFormattingMode(visual,TextFormattingMode.Display);
        using(var draw=visual.RenderOpen()){
            for(int start=0;start<text.Length;start+=columns){
                int n=Math.Min(columns,text.Length-start);
                ushort[] ids=new ushort[n];
                double[] advances=new double[n];
                for(int i=0;i<n;i++){
                    ids[i]=face.CharacterToGlyphMap[text[start+i]];
                    advances[i]=cell;
                }
                var origin=new Point(padding,(start/columns)*cell+em);
                var run=new GlyphRun(face,0,false,em,1.0f,ids,origin,advances,null,null,null,null,null,null);
                draw.DrawGlyphRun(Brushes.White,run);
            }
        }
        var dst=new RenderTargetBitmap(side,side,96,96,PixelFormats.Pbgra32);
        dst.Render(visual);
        byte[] pixels=new byte[side*side*4];
        dst.CopyPixels(pixels,side*4,0);
        int ink=0;
        for(int i=0;i<pixels.Length;i+=4){
            if(pixels[i+3]!=0)ink++;
            // Straight alpha with white RGB even on transparent pixels prevents black halos.
            pixels[i]=pixels[i+1]=pixels[i+2]=255;
        }
        if(ink==0||ink>=side*side)throw new InvalidDataException("No glyph coverage");
        var png=new PngBitmapEncoder();
        png.Frames.Add(BitmapFrame.Create(BitmapSource.Create(side,side,96,96,PixelFormats.Bgra32,null,pixels,side*4)));
        using(var output=File.Create(path))png.Save(output);
    }
    [STAThread]
    static int Main(string[] args){
        try{
            var face=new GlyphTypeface(new Uri(Path.GetFullPath(args[0])));
            string dir=args[1];
            Directory.CreateDirectory(dir);
            var index=new StringBuilder();
            foreach(var entry in face.CharacterToGlyphMap){
                int cp=entry.Key;
                if(entry.Value!=0 && ((cp>=0x3000 && cp<=0x9fff)||(cp>=0xf900 && cp<=0xfaff)||
                    (cp>=0xff01 && cp<=0xffef)||(cp>=0x2000 && cp<=0x27ff)||cp==0xb7||cp==0xd7||cp==0xf7))
                    index.Append((char)cp);
            }
            if(index.Length<10000)throw new InvalidDataException("Incomplete CJK coverage");
            string chars=index.ToString();
            File.WriteAllText(Path.Combine(dir,"index.txt"),chars,new UTF8Encoding(false));
            for(int start=0;start<chars.Length;start+=7056){
                Page(face,chars.Substring(start,Math.Min(7056,chars.Length-start)),20,84,
                    Path.Combine(dir,"page"+(start/7056)+".png"));
            }
            // Size-specific pages only need the characters in this build's dictionaries.
            var supported=new HashSet<char>(chars);
            var common=new StringBuilder();
            foreach(char ch in File.ReadAllText(args[2],Encoding.UTF8)){
                if(supported.Remove(ch))common.Append(ch);
                if(common.Length>=7056)break;
            }
            if(common.Length==0)throw new InvalidDataException("No UI characters");
            string ui=common.ToString();
            int columns=(int)Math.Ceiling(Math.Sqrt(ui.Length));
            File.WriteAllText(Path.Combine(dir,"ui.txt"),ui,new UTF8Encoding(false));
            // A 20-unit label at 250% UI scale and 120% font size needs 42 pixels.
            for(int em=8;em<=42;em++)Page(face,ui,em,columns,Path.Combine(dir,"ui"+em+".png"));
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e);return 1;}
    }
}
