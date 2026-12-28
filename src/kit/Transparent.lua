-- SimpleGraphic's fallback uses a grayscale texture. Draw these glyphs as RGBA instead.
local root="SimpleGraphic/Fonts/"
local file=io.open(root.."ClientTW/index.txt","rb")
if not file then return false end
local index=file:read("*a")
file:close()
local fonts=assert(io.open(root.."UnicodeFallback.tgf","rb"))
local percent=math.floor(tonumber(fonts:read("*a"):match('"scale"%s*:%s*([%d.]+)'))*100+0.5)
fonts:close()
local ascent=({[100]=1087,[105]=1069,[110]=1029,[115]=1015,[120]=975})[percent]
if not ascent then return false end
local slots,pages,widths={},{},{}
local n=0
for ch in index:gmatch("[\194-\244][\128-\191]+") do
    slots[ch]=n
    n=n+1
end
local function page(id)
    if pages[id]==nil then
        local handle=NewImageHandle()
        handle:Load(root.."ClientTW/page"..id..".png","CLAMP","MIPMAP")
        pages[id]=handle:IsValid() and handle or false
    end
    return pages[id]
end
local function glyph(x,y,h,ch,slot)
    local tex=page(math.floor(slot/7056))
    if not tex then return false end
    local em=h*percent*10/1448
    local factor=em/20
    local left=(slot%84)/84
    local top=(math.floor(slot/84)%84)/84
    local side=24*factor
    DrawImage(tex,x-2*factor,y+math.ceil(ascent*em/1000)-20*factor,side,side,
        left,top,left+1/84,top+1/84)
    return true
end
return function(native,width)
    return function(x,y,align,height,font,text,...)
        if type(text)~="string" or not text:find("[\194-\244]") or height<=0 then
            return native(x,y,align,height,font,text,...)
        end
        local h=math.max(1,math.floor(height))
        local r,g,b,a=GetDrawColor()
        local key=tostring(font)..":"..h
        local advances=widths[key] or {}
        widths[key]=advances
        for line in (text.."\n"):gmatch("([^\n]*)\n") do
            local left=x
            if align~="LEFT" then
                local w=width(h,font,line)
                if align=="CENTER_X" then left=math.floor(x-w/2)
                elseif align=="RIGHT_X" then left=math.floor(x-w)
                elseif align=="CENTER" then left=math.floor((GetScreenSize()-w)/2+x)
                elseif align=="RIGHT" then left=math.floor(GetScreenSize()-w-x) end
            end
            left=math.floor(left+0.5)
            local i=1
            while i<=#line do
                local esc=line:match("^%^x%x%x%x%x%x%x",i) or line:match("^%^%d",i)
                if esc then
                    SetDrawColor(esc)
                    i=i+#esc
                else
                    local ch=line:match("^[\194-\244][\128-\191]+",i)
                    local token=ch or line:match("^[^^\128-\255]+",i) or line:sub(i,i)
                    local slot=slots[token]
                    if not slot or not glyph(left,math.floor(y),h,token,slot) then
                        native(left,y,"LEFT",h,font,token)
                    end
                    local advance=advances[token] or width(h,font,token)
                    if slot then advances[token]=advance end
                    left=left+advance
                    i=i+#token
                end
            end
            y=y+h
        end
        if r then SetDrawColor(r,g,b,a) end
    end
end
