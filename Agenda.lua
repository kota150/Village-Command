-- A local seven-day agenda. Pins, checklists and supply links use the existing character plan.
local _,VC=...
table.insert(VC.tabs,3,{key='agenda',label='Agenda',icon='Interface\\Icons\\INV_Misc_PocketWatch_02',
  sub='Your week in local time. Pick a day, then an event to check in and plan supplies.'})
local week,day,filter=0,nil,'all'
local checks={'Gear repaired','Consumables','Travel ready'}
local function progress(plan)
  local done=0
  for i=1,#checks do if plan.checks and plan.checks[i] then done=done+1 end end
  return done
end
function VC.prepControls(ev,plan)
  local buttons={}
  for i,name in ipairs(checks) do
    local checked=plan.checks and plan.checks[i]
    buttons[i]={label=checked and '|cff62ea93[+] '..name..'|r' or '[ ] '..name,
      tip='Personal checklist for '..ev.title..'. Click to toggle.',
      func=function()
        plan.checks=plan.checks or {}
        plan.checks[i]=not plan.checks[i] or nil
        VC.update()
      end}
  end
  buttons[4]={label=plan.pin and '|cffffd100Unpin event|r' or 'Pin event',func=function()
    plan.pin=not plan.pin or nil; VC.update()
  end}
  buttons[5]={label='Agenda',func=function()
    week,day,filter=0,nil,'all'
    local target=date('%Y%m%d',ev.t)
    for offset=0,8 do
      if VC.weekPlan(offset,'all').byDate[target] then week=offset; break end
    end
    VC.selectTab('agenda')
  end}
  VC.buttons(buttons)
end

-- Noon avoids shifting a day when daylight saving starts or ends during the week.
function VC.weekPlan(offset,mode)
  local now=VC.now()
  local t=date('*t',now)
  t.hour,t.min,t.sec,t.isdst=12,0,0,nil
  local noon=time(t)
  local result={days={},byDate={},count=0,unanswered=0,going=0,pins=0}
  for i=1,7 do
    local stamp=noon+(offset*7+i-1)*VC.DAY
    local key=date('%Y%m%d',stamp)
    local slot={key=key,stamp=stamp,entries={},waiting=0}
    result.days[i],result.byDate[key]=slot,slot
  end
  for _,ev in ipairs(VC.upcomingEvents()) do
    local slot=result.byDate[date('%Y%m%d',ev.t)]
    if not slot and offset==0 and ev.t<=now then slot=result.days[1] end
    if slot and not VC.eventClosed(ev) then
      local plan=VC.eventPlan(ev)
      local answer=VC.SIGNUP[VC.mySignup(ev)]
      local going=answer and answer.coming
      local undecided=not answer or answer.key=='m'
      result.count=result.count+1
      if undecided then result.unanswered=result.unanswered+1 end
      if going then result.going=result.going+1 end
      if plan.pin then result.pins=result.pins+1 end
      if mode=='all' or (mode=='going' and going) or (mode=='reply' and undecided) or (mode=='pin' and plan.pin) then
        if undecided then slot.waiting=slot.waiting+1 end
        slot.entries[#slot.entries+1]={ev=ev,answer=answer,plan=plan,checked=progress(plan)}
      end
    end
  end
  return result
end

local function changeFilter(mode)
  return function() filter,day=mode,nil; VC.selectTab('agenda') end
end
local function move(n)
  return function() week,day=n,nil; VC.selectTab('agenda') end
end
VC.pages.agenda=function()
  local data=VC.weekPlan(week,filter)
  local cards={}
  for i,spec in ipairs({{'all','All events',data.count,'Show the full week'},
      {'reply','To decide',data.unanswered,'Unanswered or maybe'},
      {'going','Going',data.going,'Confirmed roles'},
      {'pin','Pinned',data.pins,'Your saved events'}}) do
    local active=filter==spec[1]
    cards[i]={value=(active and '|cff6ce6cc' or '|cffffd100')..spec[3]..'|r',
      label=(active and '> ' or '')..spec[2],sub=spec[4],onClick=changeFilter(spec[1])}
  end
  VC.cards(cards)
  VC.section(date('%b %d',data.days[1].stamp)..'  –  '..date('%b %d',data.days[7].stamp),'Local time   ·   Click a day again for the whole week')
  if day and not data.byDate[day] then day=nil end
  VC.weekStrip(data.days,day,function(key)
    if key==day then day=nil else day=key end
    VC.update()
  end)
  VC.buttons({{label='Previous week',disabled=week==0,func=move(week-1)},
    {label='Today',func=move(0)},{label='Next week',disabled=week>=8,func=move(week+1)},
    {label='New event',disabled=not VC.boardRoomFor('ev'),func=function() VC.openEventDialog(nil,day and data.byDate[day].stamp or (week>0 and data.days[1].stamp)) end},
    {label='All events',func=function() VC.selectTab('events') end}})
  local lists={}
  if GuildForgeAPI and GuildForgeAPI.Lists then
    local ok,data=pcall(GuildForgeAPI.Lists)
    if ok and type(data)=='table' then lists=data end
  end
  local shown=0
  for _,slot in ipairs(data.days) do
    if (not day or slot.key==day) and #slot.entries>0 then
      VC.section(date('%A, %b %d',slot.stamp),slot.waiting>0 and slot.waiting..' to decide' or '')
      for _,row in ipairs(slot.entries) do
        shown=shown+1
        local ev,p=row.ev,row.plan
        local s=VC.signupSummary(ev)
        local answer=row.answer and row.answer.label or 'No reply'
        local linked=lists[p.slot]
        local needT=math.max(0,(p.t or 0)-#s.lists.t)
        local needH=math.max(0,(p.h or 0)-#s.lists.h)
        local title=(p.pin and '|cffffd100* |r' or '')..date('%H:%M',ev.t)..'   '..ev.title
        local status=answer..'   ·   '..s.coming..(ev.size>0 and '/'..ev.size or '')..' going'
        local detail='Prep '..row.checked..' / '..#checks..(linked and '   ·   '..linked.title or '')
        if needT+needH>0 then detail=detail..'   ·   |cffffa660Need '..needT..' tanks, '..needH..' healers|r' end
        local open=function() VC.openBriefing(ev.id) end
        VC.line(title,status,{icon=(VC.EVENT_KIND[ev.kind] or VC.EVENT_KIND.other).icon,onClick=open})
        VC.line('|cffb0c7d5'..detail..'|r','Plan & check in  >',{onClick=open})
      end
    end
  end
  if shown==0 then VC.note('No matching events. Choose another day or click All events above to clear the filter.') end
end

-- Companion addons only receive item totals for accepted, unsent hunts.
VillageCommandAPI={version=1}
function VillageCommandAPI.HuntItems()
  local totals={}
  for _,row in ipairs(VC.deliveries()) do
    local b=row.bo
    if b.item>0 then totals[b.item]=(totals[b.item] or 0)+b.qty end
  end
  return totals
end
function VillageCommandAPI.OpenAgenda() VC.selectTab('agenda'); VC.window():Raise() end
local listeners={}
function VillageCommandAPI.OnHuntsChanged(fn)
  if type(fn)=='function' then listeners[fn]=true end
end
function VC.huntsChanged()
  for fn in pairs(listeners) do pcall(fn) end
end
if GuildForgeAPI and GuildForgeAPI.RegisterCallback then GuildForgeAPI.RegisterCallback(VC.requestRedraw) end
