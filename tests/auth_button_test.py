"""Exercise the installed import tab locally without an OAuth request, clipboard operation or browser."""
import sys,os,json,ctypes as ct
from pathlib import Path
here=Path(__file__).resolve().parents[1]/'src'/'kit'
home=Path(sys.argv[1]).resolve()
dist=home/'versions'/(home/'current.txt').read_text('ascii').strip()
os.chdir(dist)
dll= os.add_dll_directory(str(dist))
lib=ct.CDLL(str(dist/'lua51.dll'));lib.luaL_newstate.restype=ct.c_void_p
L=ct.c_void_p(lib.luaL_newstate());lib.luaL_openlibs(L);lib.lua_tolstring.restype=ct.c_char_p
def run(code):
    if lib.luaL_loadstring(L,code.encode()) or lib.lua_pcall(L,0,0,0):
        raise RuntimeError(lib.lua_tolstring(L,-1,None).decode('utf8','replace'))
def support(name):return (here/'support'/name).read_text('utf8').removeprefix('#@\n')
run('package.path="./lua/?.lua;./lua/?/init.lua;"..package.path;package.cpath="./?.dll;"..package.cpath;arg={};io.read=function()end')
run(support('_SimpleGraphic.def.lua'))
run('function GetScriptPath() return "./isolated/check" end; GetRuntimePath=GetScriptPath')
run(support('HeadlessWrapper.lua').replace('dofile("_SimpleGraphic.def.lua")','').replace('dofile("Launch.lua")','dofile("Launch.lua");function launch:CheckForUpdate()end'))
run('''
assert(build and not launch.promptMsg)
local tab=build.importTab
assert(tab.controls.authenticateButton and tab.controls.authenticateButton.onClick)
local calls=0
function Copy() error("Clipboard blocked") end
function OpenURL() error("Browser blocked") end
function launch:DownloadPage() error("Network blocked") end
function main:SaveSettings() error("Settings write blocked") end
function LaunchSubScript(s)
    assert(type(s)=="string" and loadstring(s))
    calls=calls+1;return -764
end
main.api=new("PoEAPI"):PoEAPI()
tab.controls.authenticateButton.onClick()
assert(calls==1 and launch.subScripts[-764].callback)
assert(type(tab.charImportStatus)=="function")
assert(ClientTW.text(tab.charImportStatus()):find("正在登入",1,true))
print("Button -> original authorization module -> mocked helper: OK")
local open=io.open
io.open=function(n,...)if n~="LaunchServer.lua" then return open(n,...) end end
tab.controls.authenticateButton.onClick()
assert(calls==1 and type(tab.charImportStatus)=="string")
assert(ClientTW.text(tab.charImportStatus):find("缺少授權程式",1,true))
io.open=open
print("Missing file -> Chinese error label: OK")
function LaunchSubScript()return nil end
tab.controls.authenticateButton.onClick()
assert(ClientTW.text(tab.charImportStatus):find("無法啟動授權程式",1,true))
print("Failed helper start -> Chinese error label: OK")
''')
lib.lua_close(L)
