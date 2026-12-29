using System;
using System.Diagnostics;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Windows.Forms;

namespace ClientGear {
    // Register a single non-repeating key only while PoE2 is the foreground app.
    // No keyboard hook, screen polling or background clipboard history.
    internal sealed class Hotkey : IDisposable {
        const int Id=0x493, WM_HOTKEY=0x312, WM_CLIPBOARDUPDATE=0x31D, CF_UNICODETEXT=13;
        [StructLayout(LayoutKind.Explicit, Size=40)] // project builds x64 only
        struct Input {
            [FieldOffset(0)] public uint type;
            [FieldOffset(8)] public ushort key;
            [FieldOffset(12)] public uint flags;
        }
        delegate void ForegroundEvent(IntPtr hook,uint evt,IntPtr window,int obj,int child,uint thread,uint time);
        [DllImport("user32")] static extern IntPtr SetWinEventHook(uint lo,uint hi,IntPtr module,ForegroundEvent callback,uint pid,uint tid,uint flags);
        [DllImport("user32")] static extern bool UnhookWinEvent(IntPtr hook);
        [DllImport("user32")] static extern IntPtr GetForegroundWindow();
        [DllImport("user32")] static extern uint GetWindowThreadProcessId(IntPtr window,out uint pid);
        [DllImport("user32",CharSet=CharSet.Unicode)] static extern int GetWindowText(IntPtr window,StringBuilder title,int len);
        [DllImport("user32")] static extern bool RegisterHotKey(IntPtr hwnd,int id,uint modifiers,uint key);
        [DllImport("user32")] static extern bool UnregisterHotKey(IntPtr hwnd,int id);
        [DllImport("user32")] static extern uint SendInput(uint n,Input[] inputs,int size);
        [DllImport("user32")] static extern bool AddClipboardFormatListener(IntPtr window);
        [DllImport("user32")] static extern bool RemoveClipboardFormatListener(IntPtr window);
        [DllImport("user32")] static extern uint GetClipboardSequenceNumber();
        [DllImport("user32")] static extern IntPtr GetClipboardOwner();
        [DllImport("user32")] static extern bool OpenClipboard(IntPtr hwnd);
        [DllImport("user32")] static extern bool CloseClipboard();
        [DllImport("user32")] static extern IntPtr GetClipboardData(uint format);
        [DllImport("kernel32")] static extern IntPtr GlobalLock(IntPtr handle);
        [DllImport("kernel32")] static extern bool GlobalUnlock(IntPtr handle);
        [DllImport("kernel32")] static extern UIntPtr GlobalSize(IntPtr handle);
        readonly IntPtr hwnd, hook;
        readonly ForegroundEvent foreground;
        readonly Action<string> failure;
        readonly Action<string,DateTime> captured;
        DateTime pressedAt;
        readonly Timer timeout = new Timer { Interval=1100 };
        readonly Action<string> status;
        IntPtr game;
        uint sequence, pid;
        bool registered, pending, enabled, disposed;
        Keys key;

        public static bool Valid(Keys k) {
            return (k>=Keys.A && k<=Keys.Z) || (k>=Keys.D0 && k<=Keys.D9) ||
                (k>=Keys.F1 && k<=Keys.F24 && k!=Keys.F12) || (k>=Keys.NumPad0 && k<=Keys.Divide) ||
                (k>=Keys.Oem1 && k<=Keys.Oemtilde) || (k>=Keys.Oem4 && k<=Keys.Oem8) ||
                k==Keys.Oem102 || k==Keys.Insert || k==Keys.Home || k==Keys.End || k==Keys.Pause;
        }
        public static string Label(Keys k) {
            if (k==Keys.Oemplus) return "=";
            if (k==Keys.OemMinus) return "-";
            if (k>=Keys.D0 && k<=Keys.D9) return ((int)k-(int)Keys.D0).ToString();
            return k.ToString();
        }
        internal static bool Matches(string process,string title,string path) {
            return Regex.IsMatch(process,@"^PathOfExile(?:2)?(?:_x64)?(?:Steam|EGS|Epic|_Kakao)?$",RegexOptions.IgnoreCase)
                && Regex.IsMatch(title+"\n"+path,@"Path\s*of\s*Exile\s*(?:2|II)\b|流[亡放][黯之][道路]\s*2",RegexOptions.IgnoreCase);
        }
        static bool IsGame(IntPtr w,out uint id) {
            id=0;
            if (w==IntPtr.Zero || GetWindowThreadProcessId(w,out id)==0) return false;
            try {
                using (Process p=Process.GetProcessById((int)id)) {
                    if (!p.ProcessName.StartsWith("PathOfExile",StringComparison.OrdinalIgnoreCase)) return false;
                    var title=new StringBuilder(256);
                    GetWindowText(w,title,title.Capacity);
                    return Matches(p.ProcessName,title.ToString(),"") || Matches(p.ProcessName,"",p.MainModule.FileName);
                }
            } catch (Exception) { return false; }
        }
        public Hotkey(IntPtr window, Action<string,DateTime> read, Action<string> fail, Action<string> state) {
            hwnd=window; captured=read; failure=fail; status=state;
            timeout.Tick+=delegate { End(); failure("未收到物品文字，請將游標移至裝備後重試。"); };
            foreground=delegate { if (!disposed) Refresh(); };
            hook=SetWinEventHook(3,3,IntPtr.Zero,foreground,0,0,0);
            if (hook==IntPtr.Zero) throw new InvalidOperationException("無法接收前景視窗通知。");
        }
        public void Set(Keys k,bool on) {
            if (!Valid(k)) throw new ArgumentException("請選擇單一按鍵。");
            if (registered && k!=key) { UnregisterHotKey(hwnd,Id); registered=false; }
            key=k; enabled=on;
            Refresh();
        }
        void Refresh() {
            var w=GetForegroundWindow();
            if (registered && w==game && enabled && Active()) return;
            if (registered) UnregisterHotKey(hwnd,Id);
            registered=false;
            End();
            if (enabled && IsGame(w,out pid)) {
                game=w;
                registered=RegisterHotKey(hwnd,Id,0x4000,(uint)key);
                if (!registered) { status("快捷鍵衝突"); failure("快捷鍵衝突，請換一個按鍵。"); return; }
            }
            status(!enabled ? "已暫停" : registered ? "遊戲內可錄入" : "待命 · 僅遊戲內啟用");
        }
        static Input Stroke(ushort k,bool up) { return new Input {type=1,key=k,flags=up?2u:0u}; }
        void End() {
            timeout.Stop();
            if (pending) RemoveClipboardFormatListener(hwnd);
            pending=false;
        }
        bool Active() {
            uint id;
            return registered && game==GetForegroundWindow() && GetWindowThreadProcessId(game,out id)!=0 && id==pid;
        }
        public void Receive(Message m) {
            if (disposed) return;
            if (m.Msg==WM_HOTKEY && m.WParam.ToInt32()==Id && !pending && Active()) {
                // One physical key press -> one copy -> at most one Unicode read.
                if (!AddClipboardFormatListener(hwnd)) { failure("無法接收複製通知。"); return; }
                pressedAt=DateTime.Now;
                pending=true;
                sequence=GetClipboardSequenceNumber();
                var input=new[]{Stroke(17,false),Stroke(67,false),Stroke(67,true),Stroke(17,true)};
                if (!Active() || SendInput(4,input,40)!=4) {
                    End(); failure("無法複製，請確認遊戲和助手使用相同的權限。"); return;
                }
                timeout.Start();
            } else if (m.Msg==WM_CLIPBOARDUPDATE && pending && GetClipboardSequenceNumber()!=sequence) {
                End();
                if (!Active()) return;
                string value=null;
                if (OpenClipboard(hwnd)) {
                    try {
                        uint ownerPid;
                        IntPtr owner=GetClipboardOwner();
                        if (owner!=IntPtr.Zero && (GetWindowThreadProcessId(owner,out ownerPid)==0 || ownerPid!=pid)) {
                            failure("複製來源已改變，請重試。"); return;
                        }
                        IntPtr h=GetClipboardData(CF_UNICODETEXT);
                        if (h!=IntPtr.Zero) {
                            ulong bytes=GlobalSize(h).ToUInt64();
                            if (bytes>=2 && bytes<=131072) {
                                IntPtr p=GlobalLock(h);
                                if (p!=IntPtr.Zero) {
                                    try { value=Marshal.PtrToStringUni(p,(int)(bytes/2)).Split('\0')[0]; }
                                    finally { GlobalUnlock(h); }
                                }
                            }
                        }
                    } finally { CloseClipboard(); }
                }
                if (value!=null) captured(value,pressedAt);
                else failure("無法讀取本次複製的文字，請重試。");
            }
        }
        public void Dispose() {
            disposed=true;
            if (registered) UnregisterHotKey(hwnd,Id);
            UnhookWinEvent(hook); End(); timeout.Dispose();
        }
    }
}
