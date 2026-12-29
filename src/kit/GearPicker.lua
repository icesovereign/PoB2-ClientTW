-- The Unicode Windows common dialog is opened only by the Items tab button.
-- Only list local recording days on demand. Never walk subdirectories recursively.
local ffi=require("ffi")
assert(ffi.os=="Windows" and ffi.arch=="x64","Windows x64 required")
if not pcall(ffi.typeof,"TW_OPENFILENAMEW") then
    ffi.cdef[[
    typedef struct {
        uint32_t size; void *owner; void *instance; const wchar_t *filter;
        wchar_t *custom; uint32_t maxCustom; uint32_t index; wchar_t *file;
        uint32_t maxFile; wchar_t *fileTitle; uint32_t maxTitle;
        const wchar_t *initial; const wchar_t *title; uint32_t flags;
        uint16_t offset; uint16_t ext; const wchar_t *defaultExt; intptr_t data;
        void *hook; const wchar_t *templateName; void *reserved; uint32_t reserved2; uint32_t extFlags;
    } TW_OPENFILENAMEW;
    int GetOpenFileNameW(TW_OPENFILENAMEW *);
    uint32_t CommDlgExtendedError(void);
    void *GetActiveWindow(void);
    int MultiByteToWideChar(uint32_t,uint32_t,const char*,int,wchar_t*,int);
    int WideCharToMultiByte(uint32_t,uint32_t,const wchar_t*,int,char*,int,const char*,int*);
    void *CreateFileW(const wchar_t*,uint32_t,uint32_t,void*,uint32_t,uint32_t,void*);
    int ReadFile(void*,void*,uint32_t,uint32_t*,void*);
    int CloseHandle(void*);
    uint32_t GetFullPathNameW(const wchar_t*,uint32_t,wchar_t*,wchar_t**);
    typedef struct {
        uint32_t attributes; uint32_t details[10]; wchar_t name[260]; wchar_t alternate[14];
    } TW_FIND_DATAW;
    void *FindFirstFileW(const wchar_t*, TW_FIND_DATAW*);
    int FindNextFileW(void*, TW_FIND_DATAW*);
    int FindClose(void*);
    uint32_t GetFileAttributesW(const wchar_t*);
    uint32_t GetLastError(void);
    ]]
end
local kernel,dialog,user=ffi.load("kernel32"),ffi.load("comdlg32"),ffi.load("user32")
local picker={}
local function wide(s)
    local out=ffi.new("wchar_t[?]",#s+1)
    assert(kernel.MultiByteToWideChar(65001,8,s,#s,out,#s)>0,"Invalid UTF-8")
    return out
end
local function utf8(p,n)
    local out=ffi.new("char[?]",4*n+1)
    local size=kernel.WideCharToMultiByte(65001,0,p,n,out,4*n,nil,nil)
    assert(size>0,"Invalid UTF-16")
    return ffi.string(out,size)
end
local function entries(folder,dirs,limit)
    local names={}
    local path=folder:gsub("/","\\")
    local attr=kernel.GetFileAttributesW(wide(path))
    if attr==0xffffffff or bit.band(attr,0x410)~=0x10 then return names end
    local data=ffi.new("TW_FIND_DATAW")
    local h=kernel.FindFirstFileW(wide(path..(dirs and "\\*" or "\\*.json")),data)
    if h==ffi.cast("void *",-1) then return names end
    local ok,err=pcall(function()
        repeat
            if bit.band(data.attributes,0x410)==(dirs and 0x10 or 0) then
                local n=0
                while n<260 and data.name[n]~=0 do n=n+1 end
                local name=utf8(data.name,n)
                if dirs then
                    local y,m,d=name:match("^(%d%d%d%d)%-(%d%d)%-(%d%d)$")
                    if y and tonumber(y)>0 then
                        y,m,d=tonumber(y),tonumber(m),tonumber(d)
                        local leap=y%4==0 and (y%100~=0 or y%400==0)
                        local days={31,leap and 29 or 28,31,30,31,30,31,31,30,31,30,31}
                        if days[m] and d>=1 and d<=days[m] and #entries(folder.."/"..name,false,1)>0 then
                            names[#names+1]=name
                        end
                    end
                elseif name:lower():match("%.json$") then
                    names[#names+1]=folder.."/"..name
                    if #names>=limit then return end
                end
            end
        until kernel.FindNextFileW(h,data)==0
        assert(kernel.GetLastError()==18,"Cannot list equipment folder")
    end)
    kernel.FindClose(h)
    if not ok then error(err) end
    table.sort(names,function(a,b) return a>b end)
    return names
end
function picker.days(root) return entries(root,true) end
function picker.files(folder,max) return entries(folder,false,max+1) end
function picker.paths(buffer,n)
    local parts,start={},0
    for pos=0,n-1 do
        if buffer[pos]==0 then
            if pos==start then break end
            parts[#parts+1]=utf8(buffer+start,pos-start)
            start=pos+1
        end
    end
    if #parts<=1 then return parts end
    local dir=table.remove(parts,1)
    for i,name in ipairs(parts) do
        assert(not name:find("[/\\:]"),"Invalid filename")
        parts[i]=dir.."\\"..name
    end
    return parts
end
function picker.prepare(folder,title)
    local options=ffi.new("TW_OPENFILENAMEW")
    assert(ffi.sizeof(options)==152,"Unexpected Windows dialog size")
    local storage={
        filter=wide("PoB2 Gear (*.json, *.txt)\0*.json;*.txt\0JSON (*.json)\0*.json\0Text (*.txt)\0*.txt\0\0"),
        title=wide(title),file=ffi.new("wchar_t[131072]"),initial=ffi.new("wchar_t[32768]")
    }
    local n=kernel.GetFullPathNameW(wide(folder:gsub("/","\\")),32768,storage.initial,nil)
    assert(n>0 and n<32768,"Invalid gear folder")
    options.size=ffi.sizeof(options)
    options.owner=user.GetActiveWindow()
    options.index=1
    options.filter=storage.filter
    options.file=storage.file
    options.maxFile=131072
    options.initial=storage.initial
    options.title=storage.title
    -- Explorer style, multi-select, existing files, no directory change or recent list.
    options.flags=bit.bor(0x80000,0x200,0x1000,0x800,8,4,0x02000000,0x800000)
    return options,storage
end
function picker.choose(folder,title)
    local options,storage=picker.prepare(folder,title)
    if dialog.GetOpenFileNameW(options)==0 then
        local code=dialog.CommDlgExtendedError()
        if code~=0 then error("Windows dialog "..tonumber(code)) end
        return {}
    end
    return picker.paths(storage.file,options.maxFile)
end
function picker.read(file)
    assert(file:lower():match("%.json$") or file:lower():match("%.txt$"),"Expected JSON / TXT")
    local max=1024*1024
    local buf=ffi.new("uint8_t[?]",max+1)
    local got=ffi.new("uint32_t[1]")
    local handle=kernel.CreateFileW(wide(file),0x80000000,1,nil,3,0x80,nil)
    if handle==ffi.cast("void *",-1) then error("File open failed") end
    local ok=kernel.ReadFile(handle,buf,max+1,got,nil)
    kernel.CloseHandle(handle)
    assert(ok~=0 and got[0]>0 and got[0]<=max,"Empty / unreadable / > 1 MiB")
    return (ffi.string(buf,got[0]):gsub("^\239\187\191",""))
end
return picker
