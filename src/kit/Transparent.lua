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
local function positions(chars)
    local out,n={},0
    for ch in chars:gmatch("[\194-\244][\128-\191]+") do
        out[ch]=n
        n=n+1
    end
    return out,math.ceil(math.sqrt(n))
end
local slots=positions(index)
local common=assert(io.open(root.."ClientTW/ui.txt","rb"))
local ui,columns=positions(common:read("*a"))
common:close()
local pages,widths,lastScale={},{},nil
local function page(name)
    if pages[name]==nil then
        local handle=NewImageHandle()
        handle:Load(root.."ClientTW/"..name..".png","CLAMP")
        pages[name]=handle:IsValid() and handle or false
    end
    return pages[name]
end
local function glyph(x,y,h,ch,slot,scale)
    local em=h*percent*10/1448
    local px=math.ceil(em)
    local topY=math.floor(y*scale+0.5)+math.ceil(ascent*em/1000)
    local small=px>=8 and px<=42 and ui[ch]
    local tex=small and page("ui"..px)
    local cols=columns
    local inset=px>32 and 3 or 2
    local side=px+2*inset
    if tex then
        slot=small
    else
        tex=page("page"..math.floor(slot/7056))
        if not tex then return false end
        slot=slot%7056
        cols=84
        inset=math.floor(px/10+0.5)
        side=px+2*inset
    end
    local col,row=slot%cols,math.floor(slot/cols)
    -- DrawImage multiplies by screen scale. Snap in physical space, then pass logical coordinates.
    DrawImage(tex,(math.floor(x*scale+0.5)-inset)/scale,(topY-px)/scale,
              side/scale,side/scale,col/cols,row/cols,(col+1)/cols,(row+1)/cols)
    return true
end
return function(native,width)
    return function(x,y,align,height,font,text,...)
        if type(text)~="string" or not text:find("[\194-\244]") or height<=0 then
            return native(x,y,align,height,font,text,...)
        end
        local scale=GetScreenScale and GetScreenScale() or 1
        if scale<=0 then scale=1 end
        if scale~=lastScale then pages,widths,lastScale={},{},scale end
        -- SimpleGraphic rounds the physical font height to the next even pixel.
        local h=math.floor(height*scale+0.5)
        h=h<=1 and 1 or h+h%2
        local r,g,b,a=GetDrawColor()
        local key=tostring(font)..":"..h
        local advances=widths[key] or {}
        widths[key]=advances
        for line in (text.."\n"):gmatch("([^\n]*)\n") do
            local left=x
            if align~="LEFT" then
                local w=width(height,font,line)
                if align=="CENTER_X" then left=x-w/2
                elseif align=="RIGHT_X" then left=x-w
                elseif align=="CENTER" then left=(GetScreenSize()/scale-w)/2+x
                elseif align=="RIGHT" then left=GetScreenSize()/scale-w-x end
            end
            left=math.floor(left*scale+0.5)/scale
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
                    if not slot or not glyph(left,y,h,token,slot,scale) then
                        native(left,y,"LEFT",height,font,token)
                    end
                    local advance=advances[token] or width(height,font,token)
                    if slot then advances[token]=advance end
                    left=left+advance
                    i=i+#token
                end
            end
            y=y+h/scale
        end
        if r then SetDrawColor(r,g,b,a) end
    end
end
