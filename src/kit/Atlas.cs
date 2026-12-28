// Rasterise the selected local typeface into transparent RGBA pages. No window or desktop DC.
using System;
using System.IO;
using System.Text;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

static class Atlas {
    const int Cell=24, Columns=84, Side=Cell*Columns, Count=Columns*Columns, Em=20;
    [STAThread]
    static int Main(string[] args){
        try{
            var typeface=new GlyphTypeface(new Uri(Path.GetFullPath(args[0])));
            string dir=args[1];
            Directory.CreateDirectory(dir);
            var index=new StringBuilder();
            int total=0;
            for(int page=0;page<8;page++){
                var visual=new DrawingVisual();
                int n=0;
                using(var draw=visual.RenderOpen()){
                    foreach(var entry in typeface.CharacterToGlyphMap){
                        int cp=entry.Key;
                        if(!((cp>=0x3000 && cp<=0x9fff)||(cp>=0xf900 && cp<=0xfaff)||
                            (cp>=0xff01 && cp<=0xffef)||(cp>=0x2000 && cp<=0x27ff)||cp==0xb7||cp==0xd7||cp==0xf7))continue;
                        if(entry.Value==0)continue;
                        if(n++<page*Count)continue;
                        int slot=n-1-page*Count;
                        if(slot==Count)break;
                        int x=slot%Columns*Cell, y=slot/Columns*Cell;
                        var glyph=typeface.GetGlyphOutline(entry.Value,Em,Em);
                        draw.PushTransform(new TranslateTransform(x+2,y+20));
                        draw.DrawGeometry(Brushes.White,null,glyph);
                        draw.Pop();
                        index.Append((char)cp);
                        total++;
                    }
                }
                if(n<=page*Count)break;
                var dst=new RenderTargetBitmap(Side,Side,96,96,PixelFormats.Pbgra32);
                dst.Render(visual);
                byte[] pixels=new byte[Side*Side*4];
                dst.CopyPixels(pixels,Side*4,0);
                int ink=0;
                // Keep white even at alpha 0 so bilinear filtering cannot introduce a dark halo.
                for(int i=0;i<pixels.Length;i+=4){
                    if(pixels[i+3]!=0)ink++;
                    pixels[i]=pixels[i+1]=pixels[i+2]=255;
                }
                if(ink==0 || ink>=Side*Side)throw new InvalidDataException("No glyph coverage");
                var png=new PngBitmapEncoder();
                png.Frames.Add(BitmapFrame.Create(BitmapSource.Create(Side,Side,96,96,PixelFormats.Bgra32,null,pixels,Side*4)));
                using(var output=File.Create(Path.Combine(dir,"page"+page+".png")))png.Save(output);
                if(n<=(page+1)*Count)break;
            }
            if(total<10000)throw new InvalidDataException("Incomplete CJK coverage");
            File.WriteAllText(Path.Combine(dir,"index.txt"),index.ToString(),new UTF8Encoding(false));
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e);return 1;}
    }
}
