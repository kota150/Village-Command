-- Village Command - item level: your average item level on the character screen, every guildmate's in
-- their roster tooltip, and each piece of gear's on its own tooltip.
--
-- Your own is worked out from what you're wearing, like the game's: the average over every gear slot (shirt
-- and tabard left out), an empty slot counting as 0 and a two-hander counting for both hands. Only your own
-- client can see your gear, so each Village Command tells the guild its own item level: at login and when the
-- gear changes. A guildmate logging in asks, and one guildmate answers with everyone's it knows, so tooltips
-- fill in without waiting. Your own word about yourself always beats what someone passed on.
local _,VC=...
if type(VC)~='table' then VC=VC_NS or {} end
local now,later,DAY=VC.now,VC.later,VC.DAY
local T,F=VC.to36,VC.from36
-- Values passed on are kept and shared for this long since the guildmate last said so themselves.
local KEEP=60*DAY
-- Gear changes come in bursts (swapping a set): wait this long after the last one before telling the guild.
local SETTLE=10

VC.ilvlSync={received=0,merged=0,sent=0,lastDump=0,lastBegin=0}

-- The gear slots, by name (the numbers differ between versions of the game). Shirt and tabard don't count.
local SLOTS={'HeadSlot','NeckSlot','ShoulderSlot','BackSlot','ChestSlot','WristSlot','HandsSlot','WaistSlot','LegsSlot',
  'FeetSlot','Finger0Slot','Finger1Slot','Trinket0Slot','Trinket1Slot','MainHandSlot','SecondaryHandSlot','RangedSlot'}
local TWO_HAND={INVTYPE_2HWEAPON=true,INVTYPE_RANGED=true,INVTYPE_RANGEDRIGHT=true}
-- WoW Forever (a modern client) only has these under C_Item; Classic Era has the old globals too.
local CI=C_Item or {}
local getItemInfo=CI.GetItemInfo or GetItemInfo
local getItemInfoInstant=CI.GetItemInfoInstant or GetItemInfoInstant
local function equipSlot(link)
  if getItemInfoInstant then
    local ok,_,_,_,loc=pcall(getItemInfoInstant,link)
    if ok and type(loc)=='string' then return loc end
  end
  if getItemInfo then return select(9,getItemInfo(link)) end
end
local slotIds
local function slots()
  if slotIds then return slotIds end
  local list={}
  for _,name in ipairs(SLOTS) do
    local ok,id=pcall(GetInventorySlotInfo,name)
    if ok and type(id)=='number' then list[#list+1]={name=name,id=id} end
  end
  if #list>0 then slotIds=list end
  return list
end
local function itemLevel(link)
  if not link then return nil end
  if C_Item and C_Item.GetDetailedItemLevelInfo then
    local ok,lv=pcall(C_Item.GetDetailedItemLevelInfo,link)
    if ok and tonumber(lv) and lv>0 then return lv end
  end
  if not getItemInfo then return nil end
  local lv=select(4,getItemInfo(link))
  return tonumber(lv)
end
-- The game's own number, where it keeps one (WoW Forever and retail do, even when the character screen hides
-- it): the second value is what you're wearing now.
local function gameItemLevel()
  if not GetAverageItemLevel then return nil end
  local ok,_,equipped=pcall(GetAverageItemLevel)
  if ok and not VC.isSecret(equipped) and tonumber(equipped) and equipped>0 then return tonumber(equipped) end
end
-- Your average item level, whether every item was known (the game may not have loaded an item yet), and where
-- it came from ('game' or 'gear').
function VC.myItemLevel()
  local game=gameItemLevel()
  if game then return game,true,'game' end
  if not (GetInventoryItemLink and GetInventorySlotInfo and (getItemInfo or (CI.GetDetailedItemLevelInfo))) then return nil end
  local list=slots()
  if #list==0 then return nil end
  local total,count,complete=0,0,true
  local twoHand,offHand=false,false
  local lv={}
  for _,s in ipairs(list) do
    local link=GetInventoryItemLink('player',s.id)
    if VC.isSecret(link) then return nil end
    if link then
      local l=itemLevel(link)
      if not l then complete=false end
      lv[s.name]=l or 0
      if s.name=='MainHandSlot' and TWO_HAND[equipSlot(link) or ''] then twoHand=true end
      if s.name=='SecondaryHandSlot' then offHand=true end
    end
  end
  for _,s in ipairs(list) do
    total=total+(lv[s.name] or 0); count=count+1
  end
  -- A two-hander with nothing in the off hand fills both hands.
  if twoHand and not offHand then total=total+(lv.MainHandSlot or 0) end
  if count==0 or total==0 then return nil end
  return total/count,complete,'gear'
end
function VC.fmtItemLevel(v) return v and string.format('%.1f',v):gsub('%.0$','') or '?' end

-- Saved per guild: il[member id]={v=item level, t=when they said so, self=true if they told us themselves}.
function VC.ilvlData()
  local g=VC.guildData()
  if not g then return nil end
  g.il=g.il or {}
  return g.il
end
-- A guildmate's item level and when it's from; your own is always worked out fresh.
function VC.itemLevelOf(id)
  if id and id==VC.myId() then
    local v=VC.myItemLevel()
    if v then return v,now() end
  end
  local d=VC.ilvlData()
  local rec=d and d[id or '']
  if rec then return rec.v,rec.t end
end
-- For Fun Stats: the best-geared guildmate known, and the average over everyone known.
function VC.gearStats()
  local best,bestV,sum,n
  for _,m in ipairs(VC.roster) do
    local v=VC.itemLevelOf(m.id)
    if v then
      sum,n=(sum or 0)+v,(n or 0)+1
      if not bestV or v>bestV or (v==bestV and m.short<best.short) then best,bestV=m,v end
    end
  end
  return best,bestV,n and sum/n or nil,n or 0
end
function VC.ilvlMemberLines(tip,m)
  local v,t=VC.itemLevelOf(m.id)
  if not v then return end
  local age=now()-t
  tip:AddLine('Item level '..VC.fmtItemLevel(v)..(age>DAY and ('  |cff909090('..VC.agoText(age)..')|r') or ''),1,.82,0)
end

-- The character screen ----------------------------------------------------------------------------
-- Retail shows the item level itself; elsewhere a line goes on the character model.
local label
function VC.updateCharacterItemLevel()
  if not label then return end
  local v,complete=VC.myItemLevel()
  label:SetText(v and ('Item Level |cffffffff'..VC.fmtItemLevel(v)..'|r'..(complete and '' or '|cff909090*|r')) or '')
end
function VC.makeCharacterItemLevel()
  if label or VC.flavor=='retail' then return end
  local parent=_G.CharacterModelFrame or _G.CharacterModelScene or _G.PaperDollFrame
  if not (parent and parent.CreateFontString) then
    VC.ilvlWhere='no character screen yet'
    return
  end
  VC.ilvlWhere=(parent.GetName and parent:GetName()) or 'character screen'
  label=parent:CreateFontString(nil,'OVERLAY','GameFontNormal')
  label:SetPoint('TOPLEFT',parent,'TOPLEFT',4,-4)
  label:SetJustifyH('LEFT')
  VC.ilvlLabel=label
  local host=_G.PaperDollFrame or parent
  if host.HookScript then host:HookScript('OnShow',VC.updateCharacterItemLevel) end
  VC.updateCharacterItemLevel()
end
-- The character screen can load after Village Command: try again whenever it opens.
if hooksecurefunc then
  pcall(hooksecurefunc,'ToggleCharacter',function()
    if not VC.ready then return end
    pcall(VC.makeCharacterItemLevel)
    pcall(VC.updateCharacterItemLevel)
  end)
end

-- Item tooltips -----------------------------------------------------------------------------------
-- "Item Level 66" on every piece of gear's tooltip (bags, character screen, links, loot, the auction house),
-- where the game doesn't show it itself. Bags, ammo and anything you can't wear are left alone.
local NOT_GEAR={['']=true,INVTYPE_NON_EQUIP=true,INVTYPE_NON_EQUIP_IGNORE=true,INVTYPE_BAG=true,INVTYPE_QUIVER=true,INVTYPE_AMMO=true}
local ilvlPattern
local function shownAlready(tooltip)
  if not ilvlPattern then
    local text=type(ITEM_LEVEL)=='string' and ITEM_LEVEL or 'Item Level %d'
    ilvlPattern='^'..text:gsub('%%d','%%d+'):gsub('%(','%%('):gsub('%)','%%)')
  end
  local name=tooltip.GetName and tooltip:GetName()
  if not name then return false end
  local n=tooltip.NumLines and tonumber((tooltip:NumLines())) or 0
  for i=2,math.min(n,6) do
    local line=_G[name..'TextLeft'..i]
    local text=line and line.GetText and line:GetText()
    if type(text)=='string' and not VC.isSecret(text) and text:find(ilvlPattern) then return true end
  end
  return false
end
function VC.addItemLevelLine(tooltip,link)
  if not (tooltip and link) or VC.isSecret(link) or VC.flavor=='retail' then return false end
  if VillageCommandDB and VillageCommandDB.settings and VillageCommandDB.settings.ilvlTooltips==false then return false end
  if NOT_GEAR[equipSlot(link) or ''] then return false end
  local lv=itemLevel(link)
  if not (lv and lv>0) or shownAlready(tooltip) then return false end
  tooltip:AddLine('Item Level '..math.floor(lv+.5),1,.82,0)
  if tooltip.Show then tooltip:Show() end
  return true
end
local function linkOf(tooltip)
  if not (tooltip and tooltip.GetItem) then return nil end
  local ok,_,link=pcall(tooltip.GetItem,tooltip)
  if ok then return link end
end
function VC.hookItemTooltips()
  if VC.itemTooltipsHooked or VC.flavor=='retail' then return end
  VC.itemTooltipsHooked=true
  if TooltipDataProcessor and TooltipDataProcessor.AddTooltipPostCall and Enum and Enum.TooltipDataType and Enum.TooltipDataType.Item then
    TooltipDataProcessor.AddTooltipPostCall(Enum.TooltipDataType.Item,function(tooltip)
      pcall(VC.addItemLevelLine,tooltip,linkOf(tooltip))
    end)
    return
  end
  for _,name in ipairs({'GameTooltip','ItemRefTooltip','ShoppingTooltip1','ShoppingTooltip2','ItemRefShoppingTooltip1','ItemRefShoppingTooltip2'}) do
    local tooltip=_G[name]
    if tooltip and tooltip.HookScript then
      pcall(tooltip.HookScript,tooltip,'OnTooltipSetItem',function(self) pcall(VC.addItemLevelLine,self,linkOf(self)) end)
    end
  end
end

-- Sharing -----------------------------------------------------------------------------------------
-- L|<item level x10>       my own, now (L|<x10>|? also asks for everyone's)
-- L|B, L|D|id~x10~time;... everyone's I know, L|Z: one guildmate's answer to someone logging in
local function send(line) if VC.syncOn() then VC.syncQueue(line); VC.ilvlSync.sent=VC.ilvlSync.sent+1 end end
local lastSent
function VC.sendItemLevel(ask)
  local v=VC.myItemLevel()
  if not (v and VC.syncOn()) then return false end
  local x10=math.floor(v*10+.5)
  if not ask and lastSent==x10 then return false end
  lastSent=x10
  send('L|'..x10..(ask and '|?' or ''))
  return true
end
function VC.sendItemLevels()
  local d=VC.ilvlData()
  if not d then return end
  local sy=VC.ilvlSync
  local list={}
  for id,rec in pairs(d) do
    if VC.byId[id] and rec.t>now()-KEEP then list[#list+1]=id..'~'..math.floor(rec.v*10+.5)..'~'..T(rec.t) end
  end
  -- And our own, worked out fresh.
  local mine,me=VC.myItemLevel(),VC.myId()
  if mine and me then list[#list+1]=me..'~'..math.floor(mine*10+.5)..'~'..T(now()) end
  table.sort(list)
  send('L|B')
  local line=''
  for _,piece in ipairs(list) do
    if #line>0 and #line+#piece+1>236 then send('L|D|'..line); line='' end
    line=(#line>0) and (line..';'..piece) or piece
  end
  if #line>0 then send('L|D|'..line) end
  sy.lastDump=now()
end
local function store(id,v,t,self)
  local d=VC.ilvlData()
  if not (d and id and VC.byId[id] and v and v>0 and v<2000) then return false end
  local old=d[id]
  if not self then
    -- Passed on: only fills a gap or brings something newer, and never over what they told us themselves.
    if old and (old.t>=t or (old.self and old.t>t-600)) then return false end
    if id==VC.myId() then return false end
  end
  if old and old.v==v and old.self==(self or nil) and math.abs(old.t-t)<3600 then old.t=math.max(old.t,t); return false end
  d[id]={v=v,t=t,self=self or nil}
  return true
end
function VC.ilvlMessage(rest,senderId)
  local sy=VC.ilvlSync
  sy.received=sy.received+1
  local x10,ask=(rest or ''):match('^(%d+)(|?%??)$')
  local did=false
  if x10 then
    did=store(senderId,tonumber(x10)/10,now(),true)
    -- Someone just logged in: one guildmate answers with everyone's (whoever goes first; the rest stay quiet).
    if ask=='|?' and now()-sy.lastDump>60 then
      later(3+math.random()*8,function()
        if now()-sy.lastBegin<30 or now()-sy.lastDump<60 then return end
        VC.sendItemLevels()
      end)
    end
  elseif rest=='B' then
    sy.lastBegin=now()
  else
    local body=rest:match('^D|(.*)$')
    for id,v,t in (body or ''):gmatch('([^~;]+)~(%d+)~(%w+)') do
      t=F(t)
      if t and t>1000000000 and t<=now()+600 and t>now()-KEEP and store(id,tonumber(v)/10,t,false) then did=true; sy.merged=sy.merged+1 end
    end
  end
  if did then VC.filterDirty=true; VC.requestRedraw() end
end
function VC.ilvlStatus()
  local sy=VC.ilvlSync
  local d=VC.ilvlData()
  local n=0
  if d then for id in pairs(d) do if VC.byId[id] then n=n+1 end end end
  local v,complete,from=VC.myItemLevel()
  return string.format('item level: yours %s%s%s; character screen: %s; %d guildmates known; %d messages received, %d passed on, %d sent%s',
    VC.fmtItemLevel(v),from and (' (from '..(from=='game' and 'the game' or 'your gear')..')') or ' (no item API found)',(v and not complete) and ' (some items not loaded yet)' or '',
    VC.flavor=='retail' and 'the game\'s own' or (VC.ilvlWhere or 'not added'),n,sy.received,sy.merged,sy.sent,sy.lastError and ('; last error: '..sy.lastError) or '')
end

-- Timing ------------------------------------------------------------------------------------------
local changedAt
function VC.ilvlLogin()
  VC.hookItemTooltips()
  later(2,VC.makeCharacterItemLevel)
  -- Items load a little after login; say it (and ask for everyone's) once they have.
  later(18,function() VC.sendItemLevel(true) end)
end
-- Out of combat and instances: once the gear has settled after a change, tell the guild if it moved.
function VC.ilvlTick()
  if changedAt and now()-changedAt>=SETTLE then
    changedAt=nil
    VC.sendItemLevel(false)
  end
end
local gearFrame=CreateFrame('Frame')
for _,event in ipairs({'PLAYER_EQUIPMENT_CHANGED','GET_ITEM_INFO_RECEIVED'}) do pcall(gearFrame.RegisterEvent,gearFrame,event) end
gearFrame:SetScript('OnEvent',function(_,event)
  if not VC.ready then return end
  if event=='PLAYER_EQUIPMENT_CHANGED' then changedAt=now() end
  pcall(VC.updateCharacterItemLevel)
end)
