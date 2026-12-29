from tables import *
import shutil
DIST=Path(os.environ.get('TW_DIST',HERE.parent/'PoB2-ClientTW'))
def copy(src,dst):
    dst.parent.mkdir(parents=True,exist_ok=True)
    if not dst.exists() or src.stat().st_size!=dst.stat().st_size or src.stat().st_mtime_ns!=dst.stat().st_mtime_ns:
        shutil.copy2(src,dst)
def sync(src,dst):
    for f in src.rglob('*'):
        if f.is_file():copy(f,dst/f.relative_to(src))
def localize_auth(source):
    # Only replace static HTML. Leave the callback and token handling untouched.
    for a,b in [
        ('<html lang="en">','<html lang="zh-Hant">'),
        ('PoB 2 - Authentication Complete','PoB 2 - 授權完成'),
        ('PoB 2 - Authentication Successful','PoB 2 - 授權成功'),
        ('PoB 2 - Authentication Failed','PoB 2 - 授權失敗'),
        ('Your authentication is complete! You can now return to the app.','授權已完成！現在可以返回 PoB 2。'),
        ('Authentication failed. Please try again.','授權失敗，請再試一次。')]:
        source=source.replace(a,b)
    return source
def gear_button(source):
    # Add a sibling to the existing delete control without changing list behaviour.
    anchor='self.controls.delete.enabled = function()'
    if source.count(anchor)!=1 or 'self.controls.gearBatch' in source:
        raise RuntimeError('SharedItemListControl: check batch import placement')
    return source.replace(anchor,'''self.controls.gearBatch = new("ButtonControl"):ButtonControl({ "RIGHT", self.controls.delete, "LEFT" }, { -6, 0, 100, 18 },
        function() return ClientTW.enabled and "批量匯入" or "Batch import" end,
        function() ClientTW.openGear(self.itemsTab) end)
    '''+anchor)
def atlas(face,folder):
    # Atlas.cs is part of the signed kit. Compile with the desktop .NET runtime.
    # Keep both the transient program and generated textures inside the new version.
    import subprocess,tempfile
    framework=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319'
    wpf=framework/'WPF'
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        from collections import Counter
        counts=Counter()
        for f in sorted(Path(os.environ.get('TW_DICT',HERE/'compiled')).glob('*.lua')):
            counts.update(f.read_text('utf8'))
        chars=Path(tmp)/'chars.txt'
        chars.write_text(''.join(ch for ch,_ in counts.most_common() if ord(ch)>127),'utf8')
        exe=Path(tmp)/'Atlas.exe'
        def run(*cmd):
            subprocess.run(cmd,creationflags=subprocess.CREATE_NO_WINDOW,check=True,timeout=120)
        run(framework/'csc.exe','/nologo','/target:exe','/platform:x64','/optimize+','/r:System.Xaml.dll',
            '/r:'+str(wpf/'PresentationFramework.dll'),'/r:'+str(wpf/'WindowsBase.dll'),'/r:'+str(wpf/'PresentationCore.dll'),'/out:'+str(exe),HERE/'Atlas.cs')
        run(exe,face,folder,chars)
def build():
    DIST.mkdir(exist_ok=True)
    version=re.search(r'<Version number="([^"]+)"',(SOURCE/'manifest.xml').read_text('utf8'))[1]
    for d in ('Assets','Data','TreeData'):sync(SRC/d,DIST/d)
    for f in RUNTIME.iterdir():
        if f.name in ('lua','SimpleGraphic'):sync(f,DIST/f.name)
        elif f.suffix=='.dll' and f.name!='SimpleGraphic.dll':copy(f,DIST/f.name)
        elif f.name.replace('{space}',' ')=="Path of Building-PoE2.exe":copy(f,DIST/'PoB2-ClientTW.exe')
    copy(I18N/'runtime/SimpleGraphic.dll',DIST/'SimpleGraphic.dll')
    for f in (I18N/'runtime/SimpleGraphic/Fonts').iterdir():
        if f.name.startswith(('NotoSans','UnicodeFallback')) and f.suffix!='.otf':copy(f,DIST/'SimpleGraphic/Fonts'/f.name)
    fonts=DIST/'SimpleGraphic/Fonts/UnicodeFallback.tgf'
    config=json.loads(fonts.read_text('utf8'))
    from baseline import fit,client_face
    percent=int(os.environ.get('TW_FONT','110'))
    face=None if os.environ.get('TW_DATABASE') else client_face(CACHE)
    filename='ClientTW-Game.ttf' if face else 'ClientTW-Fallback.otf'
    fit(face or I18N/'runtime/SimpleGraphic/Fonts'/config['fonts'][0]['file'],fonts.parent/filename,percent)
    atlas(fonts.parent/filename,fonts.parent/'ClientTW')
    config['fonts'][0].update(file=filename,scale=percent/100)
    fonts.write_text(json.dumps(config,indent=2),'utf8')
    for f in ('LICENSE.md','changelog.txt','help.txt'):copy(SOURCE/f,DIST/f)
    copy(I18N/'LICENSE.md',DIST/'LICENSE-i18n.md')
    (DIST/'manifest.xml').write_text(f'<?xml version="1.0" encoding="UTF-8"?>\n<PoBVersion><Version number="{version}" branch="master" platform="win32" /></PoBVersion>\n','utf8')
    sync(Path(os.environ.get('TW_DICT',HERE/'compiled')),DIST/'ClientTW')
    copy(HERE/'Transparent.lua',DIST/'Modules/Transparent.lua')
    copy(HERE/'ClientTW.lua',DIST/'Modules/ClientTW.lua')
    for name in ('GearItems.lua','GearPicker.lua','GearImport.lua'):
        copy(HERE/name,DIST/'Modules'/name)
    # PoEAPI opens this file relative to the application directory on sign-in.
    (DIST/'LaunchServer.lua').write_text(localize_auth((SRC/'LaunchServer.lua').read_text('utf8')),'utf8',newline='\n')
    if 'TW_DIST' not in os.environ:(DIST/'Builds').mkdir(exist_ok=True)
    # Patch source files in the portable copy only. Never edit Data or TreeData.
    for path in [SRC/'Launch.lua',SRC/'GameVersions.lua',*(SRC/'Classes').rglob('*.lua'),*(SRC/'Modules').rglob('*.lua')]:
        s=path.read_text('utf8')
        def replace(old,new):
            nonlocal s
            if old not in s:raise RuntimeError(f'{path.name}: anchor changed: {old}')
            s=s.replace(old,new)
        n=path.stem
        if n=='SharedItemListControl':
            s=gear_button(s)
        if n=='Launch':
            replace('APP_NAME = "Path of Building (PoE2)"','APP_NAME = "PoB2 Client TW"')
            replace('errMsg, self.main = PLoadModule("Modules/Main")','ClientTW = LoadModule("Modules/ClientTW")\n\terrMsg, self.main = PLoadModule("Modules/Main")')
            start=s.index('function launch:CheckForUpdate(')
            end=s.find('\nfunction ',start+1)
            assert end>0
            s=s[:start]+'''function launch:CheckForUpdate(inBackground)
    if not inBackground and self.main then
        self.main:OpenMessagePopup("PoB2 Client TW", "PoB2 繁體中文版  ·  F9 切換英繁顯示\\n請從安裝目錄開啟「PoB2 更新器」更新。\\n字級和啟動時的更新方式可在「PoB2 配置器」調整。")
    end
end
'''+s[end:]
            # Update on key-down without queuing a modal toast or changing layout.
            replace('if key == "F5" and self.devMode then','''if key == "F9" and ClientTW and not self.promptMsg then
        if not self.clientF9Held then
            self.clientF9Held = true
            ClientTW.enabled = not ClientTW.enabled
        end
        return
    elseif key == "F5" and self.devMode then''')
            replace('function launch:OnKeyUp(key)','''function launch:OnKeyUp(key)
    if key == "F9" then self.clientF9Held = nil return end''')
        if n=='ButtonControl':
            # In a notification, Dismiss closes a message, not a companion.
            s=s.replace('local label = self:GetProperty("label")',
                'local label = self:GetProperty("label")\n\tif label == "Dismiss" and ClientTW.enabled then label = "關閉" end')
        if n=='PoEAPI':
            replace('''local server = io.open("LaunchServer.lua", "r")
\tlocal id = LaunchSubScript(server:read("*a"), "", "ConPrintf,OpenURL,Copy", authUrl)''','''local server = io.open("LaunchServer.lua", "r")
    local script = server and server:read("*a")
    if server then server:close() end
    if not script or #script==0 then
        callback(nil,"Authorization helper missing. Rebuild with the installer.",false)
        return false
    end
    local id = LaunchSubScript(script, "", "ConPrintf,OpenURL,Copy", authUrl)
    if not id then
        callback(nil,"Could not start the authorization helper.",false)
        return false
    end''')
        if n=='ImportTab':
            # The full client league label can include both Hardcore and SSF.
            s=s.replace('self.controls.charSelectLeagueLabel, "RIGHT" }, { 4, 0, 150, 18 }',
                        'self.controls.charSelectLeagueLabel, "RIGHT" }, { 4, 0, 270, 18 }')
            replace('main.api:FetchAuthToken(function(_, errCode)','local started = main.api:FetchAuthToken(function(_, errCode)')
            replace('local clickTime = os.time()', 'if started == false then return end\n\t\tlocal clickTime = os.time()')
        if n in ('PowerReportListControl','ComparePowerReportListControl'):
            # Points in these columns are passive points, not shop currency.
            s=s.replace('label = "Points", sortable', 'label = function() return ClientTW.enabled and "點數" or "Points" end, sortable')
        if n=='CalcBreakdownControl':
            # Measure and draw the same string, with grouping applied to the
            # translated formula. Never mutate the actor's raw breakdown.
            replace('formatNumSep(line)', '(formatNumSep(ClientTW.breakdown(line)))')
            replace('DrawStringWidth(section.textSize, "VAR", line)',
                    'DrawStringWidth(section.textSize, "VAR", (formatNumSep(ClientTW.breakdown(line))))')
            for key in ('col.label','section.label','section.footer'):
                s=s.replace('"VAR", '+key, '"VAR", ClientTW.breakdown('+key+')')
                s=s.replace('"VAR", "^7"..'+key, '"VAR", "^7"..ClientTW.breakdown('+key+')')
            replace('DrawStringWidth(12, "VAR", row[col.key])',
                    'DrawStringWidth(12, "VAR", ClientTW.calcCell(col.key, row[col.key]))')
            s=s.replace('tostring(row[col.key])','tostring(ClientTW.calcCell(col.key, row[col.key]))')
            replace('tooltip:AddLine(16, "Total from "..sourceType..":")',
                    'tooltip:AddLine(16, ClientTW.breakdown("Total from "..sourceType..":"))')
            replace('tooltip:AddLine(14, line)', 'tooltip:AddLine(14, ClientTW.breakdown(line))')
            replace('if displayData == self.sourceData then', '''if displayData == self.sourceData and self.twLanguage == ClientTW.enabled then''')
            replace('self.sourceData = displayData','self.twLanguage = ClientTW.enabled\n\tself.sourceData = displayData')
            replace('function CalcBreakdownClass:Draw(viewPort)', '''function CalcBreakdownClass:Draw(viewPort)
    if self.sourceData and self.twLanguage ~= ClientTW.enabled then
        self:SetBreakdownData(self.sourceData, self.pinned, self.forceActor)
    end''')
        if n=='BreakdownGraph':
            for label in ('config.xLabel(x)','config.yLabel(y)'):
                s=s.replace('tooltip:AddLine(ttTextSize, '+label+')',
                            'tooltip:AddLine(ttTextSize, ClientTW.breakdown('+label+'))')
        if n=='Main':
            if 'TW_DIST' in os.environ:
                replace('self.userPath = GetScriptPath().."/"', 'self.userPath = GetScriptPath().."/../../"')
            replace('self.unicode = type(_G.utf8) == "table"', 'self.unicode = true')
            replace('function main:WrapString(str, height, width)','''function main:WrapString(str, height, width)
        str=ClientTW.text(str)
        if str:find("[\\194-\\244]") then return ClientTW.wrap(str,height,width) end''')
            replace('return "^8PoB Community Fork"','return ClientTW.enabled and "^8繁中  ·  F9" or "^8English  ·  F9"')
        if n=='Tooltip':
            replace('function TooltipClass:CheckForUpdate(...)\n\tlocal doUpdate = false','''function TooltipClass:CheckForUpdate(...)
    local doUpdate = self.clientLanguage ~= ClientTW.enabled
    self.clientLanguage = ClientTW.enabled''')
            replace('local fontToUse\n','text = ClientTW.text(text)\n\t\tlocal fontToUse\n')
            replace('local popup = data.keywordPopups[id]', '''local popup = data.keywordPopups[id]
        if ClientTW.enabled then
            local z=ClientTW.tables.keywordID[id] or ClientTW.text(word)
            if z~="" and plain:find(z,1,true) then word=z end
        end''')
            replace('rowStart = rowStart + rowLength + 1','rowStart = rowStart + rowLength + (line:find("[\\194-\\244]") and 0 or 1)')
        if n=='PassiveTreeView':
            replace('escapeGGGString(popup.description)','escapeGGGString(ClientTW.keyword(anchor.id,popup.description))')
            replace('.. popup.name)', '.. ClientTW.keywordName(anchor.id,popup.name))')
            replace('..node.flavourText,','..ClientTW.story(node.flavourText),')
            replace('local nodeName = node.dn','local nodeName = ClientTW.node(node)')
            replace('"^xF8E6CA" .. node.dn','"^xF8E6CA" .. nodeName')
            replace('PCall(search, node.dn:lower(),','PCall(search, ClientTW.alias(node.dn,ClientTW.node(node)):lower(),')
            replace('PCall(search, line:lower(),','PCall(search, ClientTW.alias(line):lower(),')
            replace('for i, line in ipairs(mNode.sd) do','for i, line in ipairs(((incSmallPassiveSkillEffect or 0) == 0 and localIncEffect == 0) and ClientTW.nodeLines(mNode.sd) or mNode.sd) do')
        if n=='PassiveSpec':
            replace('self.build.buildName, self.curAscendClassId == 0 and self.curClassName or self.curAscendClassName))','ClientTW.text(self.build.buildName), ClientTW.text(self.curAscendClassId == 0 and self.curClassName or self.curAscendClassName)))')
        if n=='GemSelectControl':
            replace('''nil, nil, "^ %a':-"''','''nil, nil, "^ %a%d':\\128-\\255%-"''')
            replace('((" "..gemData.name:lower()):match(pattern))','((" "..gemData.name:lower()):match(pattern) or (" "..ClientTW.gem(gemData):lower()):match(pattern))')
            replace('self.buf:lower() == self.gems[gemId].name:lower()', '(self.buf:lower() == self.gems[gemId].name:lower() or self.buf:lower() == ClientTW.gem(self.gems[gemId]):lower())')
            replace('self.gems[gemId].name:lower() == self.buf:lower()', '(self.gems[gemId].name:lower() == self.buf:lower() or ClientTW.gem(self.gems[gemId]):lower() == self.buf:lower())')
            replace('gemData and gemData.name or "<No matches>"','gemData and ClientTW.gem(gemData) or "<No matches>"')
            replace('self.skillsTab = skillsTab','self.skillsTab = skillsTab\n\tself.inactiveText = function(s) return ClientTW.tables.skill[s] and ClientTW.enabled and ClientTW.tables.skill[s] or ClientTW.text(s) end')
        if n=='ConfigTab':
            replace('self.controls.addModBtn = new("ButtonControl")',
                    'self.controls.titleEdit.clientDefaultTitle = true\n\tself.controls.addModBtn = new("ButtonControl")')
        if n=='GemTooltip':
            for field,helper in [('tagString','tags'),('gemType','tags'),('weaponRequirements','weapons')]:
                replace('.. gemInstance.gemData.'+field+',','.. ClientTW.'+helper+'(gemInstance.gemData.'+field+'),')
            replace('ipairs(grantedEffect.flavourText)','ipairs(ClientTW.story(grantedEffect.flavourText))')
            replace('.. gemInstance.gemData.name, "FONTIN SC"', '.. ClientTW.gem(gemInstance.gemData), "FONTIN SC"')
        if n=='ItemsTab':
            s=s.replace('lastSeries.haveRange = true','ClientTW.registerTier(lastSeries.label,mod)\n                lastSeries.haveRange = true')
            s=s.replace('for _, line in ipairs(rune.lines) do','for _, line in ipairs(ClientTW.runeLines(rune.lines)) do')
            # The upstream input hint uses legacy PoE1 bases. Show real PoE2
            # examples so F9 also gives players names the item editor accepts.
            for old,example in [("Abberath's Horn","Goldrim"),("Goat's Horn","Felt Cap"),
                                ("Scholar's Platinum Kris of Joy","Iron Ring")]:
                s=s.replace(f'tooltip:AddLine(14, "{old}")',f'tooltip:AddLine(14, "{example}")')
            replace('control.newVariantVisible = false','control.clientVariant = true; control.newVariantVisible = false')
            replace('self.controls.displayItemBaseVariant.list = item.baseList','self.controls.displayItemBaseVariant.clientVariant = true; self.controls.displayItemBaseVariant.list = item.baseList')
            replace('text = entry.text,','text = entry.text, clientID = entry.id,')
            replace('flavourText = flavour.text or flavour','flavourText = ClientTW.lore(flavour.clientID,flavour.text or flavour)')
            replace('typeStr = itemOrigin .. " " .. typeStr','typeStr = ClientTW.itemType(itemOrigin,typeStr)')
            replace('s_format("^x7F7F7F%s", typeStr)','s_format("^x7F7F7F%s", ClientTW.itemType(nil,typeStr))')
            replace('rarityCode..item.title,','rarityCode..ClientTW.itemLabel(item.title,"unique"),')
            replace('rarityCode..item.baseName:gsub(" %(.+%)",""),','rarityCode..ClientTW.itemLabel((item.baseName:gsub(" %(.+%)","")),"base"),')
            replace('for _, modLine in ipairs(modList) do\n\t\t\t\tlocal variantCount = item:GetModLineVariantCount(modLine)', '''local joined=ClientTW.joinMods(item,modList,dbMode,scale)
            for lineIdx, modLine in ipairs(modList) do
                local variantCount = item:GetModLineVariantCount(modLine)''')
            replace('for _ = 1, variantCount do\n\t\t\t\t\t\ttooltip:AddLine(fontSizeBig, formattedModLine,','''if joined and joined[lineIdx]~=nil then formattedModLine=joined[lineIdx] end
                    for _ = 1, formattedModLine and variantCount or 0 do
                        tooltip:AddLine(fontSizeBig, formattedModLine,''')
        if n=='ItemDBControl':
            replace('item.name:lower(), searchStr','ClientTW.alias(item.name,ClientTW.item(item)):lower(), searchStr')
            replace('line.line:lower(), searchStr','ClientTW.alias(line.line):lower(), searchStr')
            replace('colorCodes[item.rarity] .. item.name','colorCodes[item.rarity] .. ClientTW.item(item)')
        if n=='MinionSearchListControl':
            for key in ('self.data.minions[minionId].name','self.data.skills[skillId].name'):
                replace(key+':lower(), searchStr','ClientTW.alias('+key+'):lower(), searchStr')
        if n=='SearchHost':
            replace('local searchInfo = { ranges = {}, matches = true }','''local translated=type(value)=="string" and ClientTW.text(value) or value
    if translated~=value and table.concat(searchWords):find("[\\194-\\244]") then value=translated end
    local searchInfo = { ranges = {}, matches = true }''')
            replace('self.searchTerm = self.searchTerm:sub(1, -2)','self.searchTerm = self.searchTerm:gsub("[^\\128-\\191][\\128-\\191]*$", "")')
        if n=='DropDownControl':
            replace('selLabel or ""','(self.clientVariant and ClientTW.variant(selLabel) or selLabel) or ""')
            replace('DrawString(0, y, "LEFT", lineHeight, "VAR", label)','DrawString(0, y, "LEFT", lineHeight, "VAR", self.clientVariant and ClientTW.variant(label) or label)')
            replace('local strippedLabel = StripEscapes(label)','local strippedLabel = StripEscapes(self.clientVariant and ClientTW.variant(label) or ClientTW.text(label))\n\t\tif strippedLabel ~= StripEscapes(label) and not self.searchTerm:find("[\\194-\\244]") then return end')
        if n=='EditControl':
            replace('textHeight, self.font, self.buf)', 'textHeight, self.font, (self.clientDefaultTitle and self.buf == "Default") and ClientTW.text(self.buf) or self.buf)')
            # Keep user text, offsets and clipboard edits in the original language.
            s='\n'.join(line.replace('DrawStringWidth(','ClientTW.rawWidth(').replace('DrawString(','ClientTW.rawDraw(') if 'self.prompt' not in line and 'self.placeholder' not in line and 'inactiveText' not in line else line for line in s.split('\n'))
            replace('self.buf = self.buf:sub(1, self.caret - 1 - len) .. self.buf:sub(self.caret)','''while self.caret-len>1 and self.buf:byte(self.caret-len)>=128 and self.buf:byte(self.caret-len)<192 do len=len+1 end
            self.buf = self.buf:sub(1, self.caret - 1 - len) .. self.buf:sub(self.caret)''')
            replace('self.buf = self.buf:sub(1, self.caret - 1) .. self.buf:sub(self.caret + len)','''while self.caret+len<=#self.buf and self.buf:byte(self.caret+len)>=128 and self.buf:byte(self.caret+len)<192 do len=len+1 end
            self.buf = self.buf:sub(1, self.caret - 1) .. self.buf:sub(self.caret + len)''')
        target=DIST/path.relative_to(SRC)
        target.parent.mkdir(exist_ok=True,parents=True)
        if s==path.read_text('utf8'):copy(path,target)
        else:target.write_text(s,'utf8')
    print('Packaged',version,DIST)
if __name__=='__main__':build()
