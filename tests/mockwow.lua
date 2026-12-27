-- Minimal stand-in for the WoW API: enough for Village Command to load, log in, read a guild roster,
-- draw every page and make rank and note changes. Set PLAYER, REALM, INTERFACE or MY_RANK before loading
-- to vary a scenario; tests edit ROSTER and fire GUILD_ROSTER_UPDATE to simulate the guild changing.
frames={}
local function newObj(kind,name,parent)
  local o={__scripts={},__kind=kind,__name=name,__shown=true,__text='',__parent=parent,__checked=false,__scroll=0,__attrs={},__protected=false}
  return setmetatable(o,{__index=function(t,k)
    if k=='TitleText' or k=='Instructions' or k=='ScrollBar' then return nil end
    if k=='SetScript' then return function(self,ev,fn) self.__scripts[ev]=fn end end
    if k=='HookScript' then return function(self,ev,fn)
      local old=self.__scripts[ev]
      self.__scripts[ev]=old and function(...) old(...); fn(...) end or fn
    end end
    if k=='GetScript' then return function(self,ev) return self.__scripts[ev] end end
    if k=='CreateLine' then return function(self) LINES_MADE=(LINES_MADE or 0)+1; return newObj('line',nil,self) end end
    if k=='CreateTexture' or k=='CreateFontString' then return function(self) return newObj('region',nil,self) end end
    -- Like the game, an edit box runs its OnTextChanged when its text is set.
    if k=='SetText' then return function(self,v)
      self.__text=v
      local f=self.__kind=='EditBox' and self.__scripts.OnTextChanged
      if f then f(self,false) end
    end end
    if k=='SetPropagateKeyboardInput' then return function(self,v) self.__propagate=v end end
    if k=='GetText' then return function(self) return self.__text or '' end end
    if k=='Show' then return function(self) self.__shown=true; local f=self.__scripts.OnShow; if f then f(self) end end end
    if k=='Hide' then return function(self) self.__shown=false; local f=self.__scripts.OnHide; if f then f(self) end end end
    if k=='SetShown' then return function(self,v) if v then self:Show() else self:Hide() end end end
    if k=='IsShown' then return function(self) return self.__shown end end
    if k=='Enable' or k=='Disable' then return function(self) self.__disabled=(k=='Disable') end end
    if k=='SetEnabled' then return function(self,v) self.__disabled=not v end end
    if k=='IsEnabled' then return function(self) return not self.__disabled end end
    if k=='SetChecked' then return function(self,v) self.__checked=v and true or false end end
    if k=='GetChecked' then return function(self) return self.__checked end end
    if k=='Click' then return function(self) local f=self.__scripts.OnClick; if f then f(self,'LeftButton') end end end
    if k=='GetParent' then return function(self) return self.__parent end end
    if k=='SetAttribute' then return function(self,key,v)
      if self.__protected and InCombatLockdown() then error('ADDON_ACTION_BLOCKED: SetAttribute on a secure frame in combat') end
      self.__attrs[key]=v
    end end
    if k=='GetAttribute' then return function(self,key) return self.__attrs[key] end end
    if k=='GetLeft' then return function() return 300 end end
    if k=='GetTop' then return function() return 400 end end
    if k=='GetVerticalScroll' then return function(self) return self.__scroll end end
    if k=='SetVerticalScroll' then return function(self,v) self.__scroll=v end end
    if k=='SetFrameStrata' then return function(self,v) self.__strata=v end end
    if k=='SetSize' then return function(self,w,h) self.__w,self.__h=w,h end end
    if k=='GetHeight' then return function() return 300 end end
    if k=='GetWidth' or k=='GetStringHeight' or k=='GetStringWidth' or k=='GetFrameLevel' or k=='GetEffectiveScale' then return function() return 10 end end
    if k=='GetCenter' then return function() return 0,0 end end
    if k=='HasFocus' or k=='IsOwned' then return function() return false end end
    if k=='GetNormalTexture' or k=='GetCheckedTexture' or k=='GetFontString' then return function(self) return newObj('region',nil,self) end end
    if k=='RegisterEvent' then return function(self,ev) if not KNOWN_EVENTS[ev] then error('Attempt to register unknown event "'..ev..'"') end end end
    return function() return nil end
  end})
end
KNOWN_EVENTS={}
for _,e in ipairs({'ADDON_ACTION_FORBIDDEN','ADDON_ACTION_BLOCKED','PLAYER_LOGIN','PLAYER_ENTERING_WORLD','PLAYER_GUILD_UPDATE','GUILD_ROSTER_UPDATE','GUILD_RANKS_UPDATE','GUILD_MOTD','PLAYER_REGEN_ENABLED','ENCOUNTER_END','BOSS_KILL','GUILD_EVENT_LOG_UPDATE','PLAYER_EQUIPMENT_CHANGED','GET_ITEM_INFO_RECEIVED'}) do KNOWN_EVENTS[e]=true end
function CreateFrame(kind,name,parent,template)
  local f=newObj(kind,name,parent); frames[#frames+1]=f
  if type(template)=='string' and template:find('Secure') then f.__protected=true end
  if name then _G[name]=f end
  return f
end
UIParent=newObj('Frame'); Minimap=newObj('Frame'); WorldFrame=newObj('Frame')
GameTooltip=newObj('GameTooltip')
BackdropTemplateMixin={}
UISpecialFrames={}
SlashCmdList=SlashCmdList or {}
tinsert=table.insert
function wipe(t) for k in pairs(t) do t[k]=nil end return t end
function GameTooltip_Hide() end
YES,NO,CANCEL='Yes','No','Cancel'
CLOCK=1762100000
function time(t) if t then return os.time(t) end return math.floor(CLOCK) end
function date(fmt,t) return os.date(fmt,t or math.floor(CLOCK)) end
function GetTime() return CLOCK-1762000000 end
timers={}
C_Timer={After=function(s,fn) timers[#timers+1]={at=CLOCK+(s or 0),fn=fn} end}
function GetCursorPosition() return 0,0 end
function InCombatLockdown() return IN_COMBAT==true end
STATE_DRIVERS={}
function RegisterStateDriver(f,state,rule) STATE_DRIVERS[f]=rule end
function UnregisterStateDriver(f) STATE_DRIVERS[f]=nil end
function GetCVarBool() return false end
-- A click on a secure macro button: the game runs its macro as if typed. GPROMOTE says whether this version
-- of the game lets /gpromote through (true: it promotes; false: the game refuses with a message).
GPROMOTE=GPROMOTE~=false
-- GPROMOTE_PER_CLICK: the server takes only this many from one click (nil: all of them).
function VC_TEST_click(button)
  local text=button:GetAttribute('macrotext') or ''
  if #text>255 then error('macro longer than 255 characters') end
  local taken=0
  MACROS_RUN=(MACROS_RUN or 0)+1
  for line in text:gmatch('[^\n]+') do
    local name=line:match('^/gpromote (.+)$')
    if name then
      MACRO_LINES=(MACRO_LINES or 0)+1
      if not GPROMOTE then print('You can\'t do that right now.')
      elseif GPROMOTE_PER_CLICK and taken>=GPROMOTE_PER_CLICK then -- dropped by the server
      else taken=taken+1; GuildPromote(name) end
    end
  end
  local post=button.__scripts.PostClick
  if post then post(button,'LeftButton',false) end
end
RAID_NOTICES={}
RaidWarningFrame={}
ChatTypeInfo={RAID_WARNING={r=1,g=.28,b=0}}
function RaidNotice_AddMessage(frame,text) RAID_NOTICES[#RAID_NOTICES+1]=text end
SOUNDS={}
function PlaySound(id) SOUNDS[#SOUNDS+1]=id end
function GetCoinTextureString(c) return math.floor(c/10000)..'g' end
RAID_CLASS_COLORS={WARRIOR={r=.78,g=.61,b=.43},MAGE={r=.41,g=.8,b=.94},PRIEST={r=1,g=1,b=1},ROGUE={r=1,g=.96,b=.41},HUNTER={r=.67,g=.83,b=.45}}

-- Confirmations (Village Command's own box): a test can say no with DECLINE_POPUPS; otherwise every one is
-- accepted at once by clicking its Yes button. Each question is recorded in POPUPS.
POPUPS={}
function VC_TEST_answerPopup(vc)
  local ask=vc.ask
  vc.ask=function(text,run)
    POPUPS[#POPUPS+1]={text=text}
    ask(text,run)
    local d=vc.askFrame
    if DECLINE_POPUPS then d.no.__scripts.OnClick(d.no) else d.yes.__scripts.OnClick(d.yes) end
  end
end
PRINTED={}
function print(s) PRINTED[#PRINTED+1]=tostring(s) end

ADDON_FOLDER=ADDON_FOLDER or 'VillageCommand'
C_AddOns={GetAddOnMetadata=function(name,field)
  if name~=ADDON_FOLDER then error('Couldn\'t find AddOn "'..tostring(name)..'"') end
  return '@project-version@'
end,IsAddOnLoaded=function(name) return LOADED_ADDONS and LOADED_ADDONS[name] or false end}

REALM=REALM or 'Living Flame'
PLAYER=PLAYER or 'Arcbinky'
function GetRealmName() return REALM end
-- GROUP: the other people in your party or raid, {unit={name,second}} (second: realm, or surname on Forever).
GROUP={}
IN_RAID=false
function UnitName(unit)
  if unit==nil or unit=='player' then return PLAYER,SURNAME end
  local x=GROUP[unit]
  if x then return x[1],x[2] end
end
function UnitExists(unit) return unit=='player' or GROUP[unit]~=nil end
function GetNumGroupMembers() local n=0; for _ in pairs(GROUP) do n=n+1 end return n>0 and n+(IN_RAID and 0 or 1) or 0 end
function IsInRaid() return IN_RAID end
-- Items: BAGS[itemId]=count; ITEMS[itemId]=name.
BAGS,ITEMS={},{[12359]='Thorium Bar'}
function GetItemCount(id) return BAGS[id] or 0 end
ITEM_LEVELS={}
function GetItemInfo(id)
  if type(id)=='string' then id=tonumber(id:match('item:(%d+)')) end
  local n=ITEMS[id]
  if n then local lv=ITEM_LEVELS[id] or {}; return n,'|cffffffff|Hitem:'..id..'::::::::60:::::|h['..n..']|h|r',4,lv[1],60,'Armor','Cloth',1,lv[2] end
end
-- Gear: GEAR[slot name]=item id (the item needs ITEMS and ITEM_LEVELS). NO_RANGED_SLOT: retail's slots.
GEAR=GEAR or {}
local SLOT_IDS={HeadSlot=1,NeckSlot=2,ShoulderSlot=3,ShirtSlot=4,ChestSlot=5,WaistSlot=6,LegsSlot=7,FeetSlot=8,WristSlot=9,HandsSlot=10,
  Finger0Slot=11,Finger1Slot=12,Trinket0Slot=13,Trinket1Slot=14,BackSlot=15,MainHandSlot=16,SecondaryHandSlot=17,RangedSlot=18,TabardSlot=19}
function GetInventorySlotInfo(name)
  if name=='RangedSlot' and NO_RANGED_SLOT then error('Invalid inventory slot') end
  local id=SLOT_IDS[name]
  if not id then error('Invalid inventory slot') end
  return id
end
function GetInventoryItemLink(unit,slot)
  if unit~='player' then return nil end
  for name,id in pairs(SLOT_IDS) do
    if id==slot and GEAR[name] then return '|cffa335ee|Hitem:'..GEAR[name]..'::::::::60:::::|h[x]|h|r' end
  end
end
CharacterModelFrame=nil
PaperDollFrame=nil
function GetItemIcon() return 'Interface\\Icons\\INV_Ingot_Thorium' end
CHAT={}
function SendChatMessage(text,channel) if #text>255 then error('chat message too long') end CHAT[#CHAT+1]={text,channel} end
HOOKS={}
function hooksecurefunc(a,b,c) if type(a)=='string' then HOOKS[a]=b else HOOKS[b]=c end end
function ChatEdit_InsertLink(link) if HOOKS.ChatEdit_InsertLink then HOOKS.ChatEdit_InsertLink(link) end return false end
WHISPERED={}
function ChatFrame_SendTell(name) WHISPERED[#WHISPERED+1]=name end
function GetBuildInfo() return '1.15.0',1,'',INTERFACE or 11509 end
function GetMaxPlayerLevel() return 60 end

-- The guild ------------------------------------------------------------------------------------------
RANKS={'Guild Master','Officer','Veteran','Member','Initiate'}
MY_RANK=MY_RANK or 1
function IsInGuild() return true end
function GetGuildInfo() return 'Hidden Leaf',RANKS[MY_RANK+1],MY_RANK end
function GuildControlGetNumRanks() return #RANKS end
function GuildControlGetRankName(i) return RANKS[i] end
function GetGuildRosterMOTD() return 'Raid Friday at 8!' end
SHOW_OFFLINE=true
function GetGuildRosterShowOffline() return SHOW_OFFLINE end
function SetGuildRosterShowOffline(v) SHOW_OFFLINE=v end
ROSTER_REQUESTS=0
C_GuildInfo={GuildRoster=function() ROSTER_REQUESTS=ROSTER_REQUESTS+1 end}
-- Addon messages: Blizzard's pace (a burst of 10, then 1 a second; over it the send fails with 3) and the
-- 255-byte limit. Sent messages wait in OUT for the test's guild channel to deliver.
OUT={}
C_ChatInfo={
  RegisterAddonMessagePrefix=function(p) PREFIXES=PREFIXES or {}; PREFIXES[p]=true; return true end,
  SendAddonMessage=function(p,m,c)
    if #m>255 then error('addon message too long: '..#m) end
    ALLOWANCE=ALLOWANCE or {left=10,at=CLOCK}
    local a=ALLOWANCE
    a.left=math.min(10,a.left+(CLOCK-a.at)); a.at=CLOCK
    if a.left<1 then THROTTLED=(THROTTLED or 0)+1; return 3 end
    a.left=a.left-1
    OUT[#OUT+1]={p,m,c}
    return 0
  end,
}
function IsInInstance() return IN_INSTANCE==true,IN_INSTANCE and (INSTANCE_TYPE or 'raid') or 'none' end
-- The instance you're in: INSTANCE={name,id}.
function GetInstanceInfo() local x=INSTANCE or {'Molten Core',409} return x[1],'raid',9,'40 Player',40,0,false,x[2] end
-- Raid roster extras: OFFLINE[name]=true for a disconnected raid member, ELSEWHERE[name]=true for one in another zone.
function GetRaidRosterInfo(i)
  local x=GROUP['raid'..i]
  if not x then return nil end
  local zone=(ELSEWHERE and ELSEWHERE[x[1]]) and 'Orgrimmar' or ((INSTANCE or {'Molten Core'})[1])
  return x[1],0,1,60,'Warrior','WARRIOR',zone,not (OFFLINE and OFFLINE[x[1]])
end
function GetRealZoneText() return IN_INSTANCE and (INSTANCE or {'Molten Core'})[1] or 'Orgrimmar' end
local classes={{'Warrior','WARRIOR'},{'Mage','MAGE'},{'Priest','PRIEST'},{'Rogue','ROGUE'},{'Hunter','HUNTER'}}
local zones={'Orgrimmar','Stranglethorn Vale','Blackrock Mountain','Tanaris'}
ROSTER={}
-- Forever names never contain digits, so there "Member20" is "Memberca" (each digit becomes a letter).
function TESTNAME(base)
  if INTERFACE==16001 then return (base:gsub('%d',function(d) return string.char(97+tonumber(d)) end)) end
  return base
end
local function suffix(name) name=TESTNAME(name); if INTERFACE==16001 then return name end return name..'-'..REALM:gsub('%s','') end
-- Forever lists you as "First Surname".
ROSTER[1]={name=suffix(PLAYER..((INTERFACE==16001 and SURNAME) and (' '..SURNAME) or '')),rank=MY_RANK,level=60,class=1,online=true,note='Main',onote='',zone=1}
for i=2,30 do
  ROSTER[i]={name=suffix('Member'..i),rank=(i<=3 and 2) or (i<=10 and 3) or 4,level=(i*7)%60+1,class=(i%5)+1,
    online=(i%3==0),note=(i%4==0) and ('Alt of Member'..(i-1)) or '',onote=(i%5==0) and 'Trial' or '',zone=(i%4)+1,away=i*86400}
end
ROSTER[2].rank=0
-- Other players in the same guild, for tests with several clients: {name, rank, level, online}.
for _,x in ipairs(EXTRA_MEMBERS or {}) do
  ROSTER[#ROSTER+1]={name=suffix(x[1]),rank=x[2],level=x[3],class=1,online=x[4]~=false,note='',onote='',zone=1}
end
-- Like the real one: total, online, and online including mobile. Callers must use only the first value.
function GetNumGuildMembers()
  local online=0
  for _,m in ipairs(ROSTER) do if m.online then online=online+1 end end
  return #ROSTER,online,online
end
function GetGuildRosterInfo(i)
  local m=ROSTER[i]
  if not m then return nil end
  local c=classes[m.class]
  return m.name,RANKS[m.rank+1],m.rank,m.level,c[1],m.online and zones[m.zone] or '',m.note,m.onote,m.online,0,c[2]
end
function GetGuildRosterLastOnline(i)
  local m=ROSTER[i]
  if not m or m.online then return nil end
  local days=math.floor((m.away or 0)/86400)
  return 0,0,days,0
end
-- The guild event log: GUILD_LOG={{kind,player1,player2,hoursAgo}}, listed oldest first like the game
-- seems to (GUILD_LOG_NEWEST_FIRST=true lists it the other way round). Names are as the roster has them.
GUILD_LOG=GUILD_LOG or {}
LOG_QUERIES=0
function QueryGuildEventLog() LOG_QUERIES=LOG_QUERIES+1 end
function GetNumGuildEvents() return #GUILD_LOG end
function GetGuildEventInfo(i)
  local x=GUILD_LOG_NEWEST_FIRST and GUILD_LOG[#GUILD_LOG+1-i] or GUILD_LOG[i]
  if not x then return nil end
  local h=x[4] or 0
  return x[1],x[2],x[3],0,0,0,math.floor(h/24),h%24
end
local function find(name) for _,m in ipairs(ROSTER) do if m.name==name then return m end end end
CALLS={}
CAN={promote=true,demote=true,publicNote=true,officerNote=true,viewOfficer=true}
function CanGuildPromote() return CAN.promote end
function CanGuildDemote() return CAN.demote end
function CanEditPublicNote() return CAN.publicNote end
function CanEditOfficerNote() return CAN.officerNote end
function CanViewOfficerNote() return CAN.viewOfficer end
-- The server's rules: only for people below you, never to your rank or above, never below the lowest.
function GuildPromote(name)
  CALLS[#CALLS+1]='promote '..name
  local m=find(name)
  if m and m.rank-1>MY_RANK then m.rank=m.rank-1 else CALLS[#CALLS]=CALLS[#CALLS]..' REFUSED' end
end
function GuildDemote(name)
  CALLS[#CALLS+1]='demote '..name
  local m=find(name)
  if m and m.rank>MY_RANK and m.rank<#RANKS-1 then m.rank=m.rank+1 else CALLS[#CALLS]=CALLS[#CALLS]..' REFUSED' end
end
function GuildRosterSetPublicNote(i,text)
  if #text>31 then error('note too long') end
  CALLS[#CALLS+1]='note '..ROSTER[i].name..' '..text; ROSTER[i].note=text
end
function GuildRosterSetOfficerNote(i,text)
  if #text>31 then error('note too long') end
  CALLS[#CALLS+1]='onote '..ROSTER[i].name..' '..text; ROSTER[i].onote=text
end

-- Test helpers -------------------------------------------------------------------------------------
function VC_TEST_fire(event,...)
  for _,f in ipairs(frames) do
    local h=f.__scripts.OnEvent
    if h then h(f,event,...) end
  end
end
function VC_TEST_tick(seconds)
  local step=0.1
  for _=1,math.floor((seconds or 0.1)/step+.5) do
    CLOCK=CLOCK+step
    local due={}
    for i=#timers,1,-1 do if timers[i].at<=CLOCK then due[#due+1]=timers[i].fn; table.remove(timers,i) end end
    for _,fn in ipairs(due) do fn() end
    for _,f in ipairs(frames) do
      -- Like the game: only shown frames get OnUpdate.
      local h=f.__shown and f.__scripts.OnUpdate
      if h then h(f,step) end
    end
  end
end
-- Writes a value the way WoW writes SavedVariables, for the Discord companion's tests.
function VC_TEST_serialize(v,indent)
  indent=indent or ''
  local t=type(v)
  if t=='string' then return string.format('%q',v) end
  if t=='number' then
    if v==math.floor(v) and math.abs(v)<1e15 then return string.format('%d',v) end
    return string.format('%.17g',v)
  end
  if t=='boolean' then return tostring(v) end
  if t~='table' then return 'nil' end
  local keys={}
  for k in pairs(v) do if type(k)=='string' or type(k)=='number' then keys[#keys+1]=k end end
  table.sort(keys,function(a,b) if type(a)~=type(b) then return type(a)=='number' end return a<b end)
  local out={'{'}
  for _,k in ipairs(keys) do
    local key=type(k)=='string' and string.format('[%q]',k) or ('['..k..']')
    out[#out+1]=indent..'\t'..key..' = '..VC_TEST_serialize(v[k],indent..'\t')..','
  end
  out[#out+1]=indent..'}'
  return table.concat(out,'\n')
end
