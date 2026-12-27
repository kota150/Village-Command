-- Personal briefing. Read the existing boards on demand, without another sync channel.
local _,VC=...
table.insert(VC.tabs,2,{key='briefing',label='Briefing',icon='Interface\\Icons\\INV_Misc_Note_01',
  sub='Your event check-in, bounty deliveries, craft orders and bank duties'})
local selectedEvent
local function go(key) return function() VC.selectTab(key) end end
local function read(api,method,...)
  if type(api)~='table' or type(api[method])~='function' then return end
  local ok,value=pcall(api[method],...)
  if ok and type(value)=='table' then return value end
end
local function forge(tab)
  return function()
    if SlashCmdList.GUILDFORGE then SlashCmdList.GUILDFORGE(tab) end
  end
end

-- A member in the party without a firm signup is a walk-in, even if marked Maybe.
function VC.checkIn(ev)
  local s=VC.signupSummary(ev)
  local inParty,confirmed={},{}
  local out={summary=s,here=0,missing={},extra={}}
  if VC.inGroup() then
    for _,id in ipairs(VC.groupMembers()) do inParty[id]=true end
  end
  for _,role in ipairs(VC.SIGNUPS) do
    if role.coming then
      for _,su in ipairs(s.lists[role.key]) do
        confirmed[su.id]=true
        if inParty[su.id] then out.here=out.here+1
        else out.missing[#out.missing+1]={name=su.n,role=role.label,member=su.m} end
      end
    end
  end
  for id in pairs(inParty) do
    if not confirmed[id] then out.extra[#out.extra+1]=VC.byId[id].short end
  end
  table.sort(out.extra)
  return out
end

-- Allocate a shared stack just once, to accepted hunts in deadline order.
function VC.deliveries()
  local list,left={},{}
  for _,bo in ipairs(VC.openBounties()) do
    local claim=VC.myHunt(bo)
    if claim and claim.st=='on' then list[#list+1]={bo=bo} end
  end
  table.sort(list,function(a,b)
    if a.bo.exp==b.bo.exp then return a.bo.id<b.bo.id end
    return a.bo.exp<b.bo.exp
  end)
  for _,row in ipairs(list) do
    local bo=row.bo
    if bo.item>0 then
      local n=left[bo.item] or VC.itemCount(bo.item)
      row.packed=math.min(n,bo.qty)
      left[bo.item]=n-row.packed
    end
  end
  return list
end

local function events()
  local list={}
  for _,ev in ipairs(VC.upcomingEvents()) do
    if not VC.eventClosed(ev) then list[#list+1]=ev end
  end
  return list
end
function VC.briefLink()
  local list=events()
  local n=0
  for _,ev in ipairs(list) do if not VC.mySignup(ev) then n=n+1 end end
  VC.line('|cffffd100My briefing|r   '..n..' unanswered events   ·   '..#VC.deliveries()..' active hunts',
    'Check in and plan supplies  >',{icon='Interface\\Icons\\INV_Misc_Note_01',onClick=go('briefing')})
end

-- Personal planning data stays outside the shared event records and their digest.
function VC.eventPlan(ev)
  local g,me=VC.guildData(),VC.myId()
  if not g or not me then return {} end
  g.eventPlans=g.eventPlans or {}
  local byEvent=g.eventPlans[me] or {}
  g.eventPlans[me]=byEvent
  byEvent[ev.id]=byEvent[ev.id] or {}
  return byEvent[ev.id]
end
function VC.openBriefing(id)
  selectedEvent=id
  VC.selectTab('briefing')
end
local function roleMenu(anchor,ev,p,key,label)
  local items={}
  local other=p[key=='t' and 'h' or 't'] or 0
  local max=ev.size>0 and math.max(0,ev.size-other) or 40
  for n=0,max do
    items[#items+1]={text=n==0 and 'No target' or label..'  '..n,func=function()
      p[key]=n>0 and n or nil
      VC.update()
    end}
  end
  VC.showMenu(anchor,items)
end
local function listMenu(anchor,p,lists)
  local items={{text='Follow active list',func=function() p.slot=nil; VC.update() end}}
  for i,entry in ipairs(lists) do
    items[#items+1]={text=i..'. '..entry.title..'  ('..entry.recipes..')',func=function() p.slot=i; VC.update() end}
  end
  VC.showMenu(anchor,items)
end

local function drawTargets(ev,roles,p,lists)
  VC.buttons({
    {label='Tanks: '..(p.t or '—'),tip='Set a personal target for this event.',func=function(b) roleMenu(b,ev,p,'t','Tanks') end},
    {label='Healers: '..(p.h or '—'),tip='Set a personal target for this event.',func=function(b) roleMenu(b,ev,p,'h','Healers') end},
    {label=p.slot and 'Supplies: list '..p.slot or 'Link supplies',disabled=not lists,
      tip='Choose a GuildForge list for this event. This only changes your briefing.',func=function(b) listMenu(b,p,lists) end},
    {label='Reset plan',disabled=not (p.t or p.h or p.slot),func=function() p.t,p.h,p.slot=nil,nil,nil; VC.update() end},
  })
  if p.t or p.h then
    local t=math.max(0,(p.t or 0)-#roles.t)
    local h=math.max(0,(p.h or 0)-#roles.h)
    local gap=t+h
    local free=ev.size-#roles.t-#roles.h-#roles.d
    local note=gap==0 and '|cff40ff40Role targets met|r' or ('Need '..t..' tanks and '..h..' healers')
    if ev.size>0 and gap>0 and free<gap then note=note..'  ·  |cffffa04dToo few open spots for these targets|r' end
    VC.line(note,'Personal targets')
  end
end

-- Both addons can independently see the same bag stacks. Flag only what is double-counted.
function VC.materialConflicts(hunts,plan)
  local used,conflicts={},{}
  for _,row in ipairs(hunts) do
    if row.packed then used[row.bo.item]=(used[row.bo.item] or 0)+row.packed end
  end
  for _,line in ipairs(plan and plan.lines or {}) do
    if line.bags then
      local overlap=(used[line.id] or 0)+line.packed-line.bags
      if overlap>0 then conflicts[#conflicts+1]={name=line.name,qty=overlap} end
    end
  end
  return conflicts
end

local function drawEvent(list)
  local index=1
  for i,ev in ipairs(list) do if ev.id==selectedEvent then index=i end end
  local ev=list[index]
  if not ev then
    VC.section('Event check-in')
    VC.line('No upcoming events','Open Events  >',{onClick=go('events')})
    return
  end
  local function move(offset)
    return function() selectedEvent=list[index+offset].id; VC.update() end
  end
  local check=VC.checkIn(ev)
  local s=check.summary
  local roles=s.lists
  VC.section(ev.title,VC.whenText(ev.t)..'  ·  '..VC.untilText(ev.t))
  local seats=ev.size-s.coming
  local space=ev.size==0 and 'No size limit' or (seats<0 and -seats..' over target' or seats..' spots left')
  VC.line(#roles.t..' tanks   ·   '..#roles.h..' healers   ·   '..#roles.d..' damage   ·   '..#roles.m..' maybe',space)
  if ev.note and ev.note~='' then VC.note(ev.note) end
  local mine=VC.mySignup(ev)
  local buttons={}
  for _,role in ipairs(VC.SIGNUPS) do
    buttons[#buttons+1]={label=mine==role.key and '|cff40ff40'..role.label..' (you)|r' or role.label,
      tip='Set your signup for '..ev.title,func=function() VC.signUp(ev.id,role.key) end}
  end
  VC.buttons(buttons)
  VC.buttons({
    {label='Previous',disabled=index==1,func=move(-1)},
    {label='Next  '..index..' / '..#list,disabled=index==#list,func=move(1)},
    {label='All events',func=go('events')},
    {label='Take attendance',disabled=not VC.canManage(ev) or check.here+#check.extra<2,
      tip='Record all guildmates in your group for this event.',func=function() VC.takeAttendance(ev.id) end},
    {label='Copy next week',disabled=not VC.canManage(ev) or not VC.boardRoomFor('ev') or ev.t>VC.now()+53*VC.DAY,tip='Open a new draft seven days later. Signups and attendance stay with the original.',
      func=function() VC.openEventDialog(ev.id,nil,true) end},
  })
  local p=VC.eventPlan(ev)
  drawTargets(ev,roles,p,read(GuildForgeAPI,'Lists'))
  VC.prepControls(ev,p)
  if VC.inGroup() then
    VC.bar('Confirmed in group',check.here,s.coming,check.here..' / '..s.coming,{.3,.8,.54},nil,#check.extra..' walk-ins')
    if #check.extra>0 then VC.note('Without a confirmed role: '..table.concat(check.extra,', ')) end
    for _,row in ipairs(check.missing) do
      local m=row.member
      local tell=ChatFrame_SendTell or (ChatFrameUtil and ChatFrameUtil.SendTell)
      local canTell=m and m.online and tell
      VC.line(row.role..'  ·  '..row.name,canTell and 'Open whisper  >' or 'Not in group',
        {online=m and m.online,onClick=canTell and function() tell(m.name) end or nil})
    end
  else VC.note('Join a group to compare signups with the guildmates present.') end
  return p.slot
end

VC.pages.briefing=function()
  local list,hunts=events(),VC.deliveries()
  local work=read(VC.bankAPI(),'Work')
  local orders=read(GuildForgeAPI,'Work')
  local standing,rank=VC.vpStanding(VC.myId())
  VC.cards({
    {value=tostring(#list),label='Events',sub='Open weekly agenda',onClick=go('agenda')},
    {value=tostring(#hunts),label='Deliveries',sub='Active hunts',onClick=go('bounties')},
    {value=orders and tostring(#orders) or '—',label='Craft orders',sub='Taken or available',onClick=orders and forge('requests') or go('forge')},
    {value=standing and string.format('%.1f',standing.vp) or '—',label='Village Points',sub=rank and 'Priority rank '..rank or 'View standings',onClick=go('points')},
  })
  local slot=drawEvent(list)
  local linked=slot and read(GuildForgeAPI,'PlanFor',slot)
  local plan=linked or read(GuildForgeAPI,'SupplyPlan')
  local function openSupplies()
    if linked then GuildForgeAPI.OpenList(slot) else forge('shopping')() end
  end
  local api=VC.bankAPI()
  local function combined()
    if api and api.OpenSupplies then api.OpenSupplies('all',plan and plan.slot) else openSupplies() end
  end
  if api and api.OpenSupplies then
    VC.buttons({{label='Plan supplies',tip='Combine this crafting list with your active hunts and personal targets in GuildHold.',func=combined},
      {label='Delivery inbox',func=function() api.OpenWork('inbox') end},
      {label='Bank duties',func=function() api.OpenWork() end},
      {label='Craft orders',disabled=not orders,func=forge('requests')}})
  end
  VC.section('Bounty deliveries','Bags allocated by earliest deadline')
  if #hunts==0 then VC.line('No outstanding hunts','Find a bounty  >',{onClick=go('bounties')}) end
  for _,row in ipairs(hunts) do
    local b=row.bo
    local progress=row.packed and (row.packed==b.qty and '|cff40ff40Ready|r' or row.packed..' / '..b.qty) or 'Task'
    VC.line(b.title..'  ·  '..b.bn,progress..'  ·  due '..VC.untilText(b.exp),{onClick=go('bounties')})
  end
  for _,shared in ipairs(VC.materialConflicts(hunts,plan)) do
    VC.line('|cffffa04d'..shared.name..'  ·  '..shared.qty..' counted for both hunts and crafts|r','Review supplies  >',{onClick=combined})
  end
  VC.section('GuildForge',linked and 'Linked event supplies' or 'Active shopping list')
  if plan then
    if plan.totalCrafts then
      VC.line(plan.title..'  ·  '..plan.ready..' / '..plan.totalCrafts..' crafts ready','Open list  >',{onClick=openSupplies})
    end
    VC.bar('List '..(plan.slot or 1)..' in bags',plan.packed,plan.need,plan.packed..' / '..plan.need,{.4,.68,.98},nil,plan.recipes..' recipes')
    if plan.unknown>0 then VC.note('Incomplete materials for '..plan.unknown..' recipes. Totals cover known items only.') end
    VC.line(plan.bank..' to withdraw  ·  '..plan.pending..' requested  ·  '..plan.short..' left to source','Shopping list  >',{onClick=openSupplies})
    for _,line in ipairs(plan.lines) do
      if line.short>0 then VC.line(line.name,'Need '..line.short,{icon=VC.itemIcon(line.id),onClick=openSupplies}) end
    end
  else VC.note('Enable the updated GuildForge to see your supply plan here.') end
  for _,order in ipairs(orders or {}) do
    VC.line(order.qty..'× '..order.name..'  ·  '..order.who,order.taken and '|cff40ff40You took this order|r' or 'Can craft  >',{onClick=forge('requests')})
  end
  VC.section('GuildHold',work and (work.review..' to review  ·  '..work.mail..' to mail') or '')
  if work then
    if work.warnings and work.warnings>0 then
      VC.line('|cffffa04d'..work.warnings..' guild orders need a stock check|r','Inspect shortages  >',
        {onClick=function() GuildBankToonsAPI.OpenWork('short') end})
    end
    for _,delivery in ipairs(work.deliveries or {}) do
      local status=delivery.status=='approved' and 'Approved' or 'Awaiting approval'
      VC.line('Incoming  ·  '..delivery.label..' from '..delivery.source,delivery.warning or status,
        {onClick=function() GuildBankToonsAPI.OpenWork('inbox') end})
    end
    if #work.tasks==0 then VC.line('Nothing to approve or mail','Open requests  >',{onClick=function() VC.openBank('requests') end}) end
    for _,task in ipairs(work.tasks) do
      VC.line(task.label..'  ·  '..task.source,(task.kind=='mail' and 'Mail to ' or 'Review for ')..task.recipient,{onClick=GuildBankToonsAPI.OpenWork})
    end
  else VC.note('Enable the updated GuildHold to see requests assigned to you.') end
  VC.buttons({{label='Refresh briefing',func=function() VC.update() end},{label='Guild bank',func=go('bank')},{label='Professions',func=go('forge')}})
end
