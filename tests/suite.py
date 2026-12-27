"""Run all three sibling checkouts against one simulated WoW client."""
from pathlib import Path
from run_tests import lua51, MOCK

root = Path(__file__).resolve().parents[2]
lua = lua51.LuaRuntime(unpack_returned_tuples=True)
lua.execute(MOCK)
lua.execute('StaticPopupDialogs={} function GetLocale() return "enUS" end')
load = lua.eval('function(src,name,ns,file) assert(loadstring(src,"@"..file))(name,ns) end')
for folder, addon in [('GuildBankToons','GuildBankToons'),('GuildForge','GuildForge'),('Village-Command','VillageCommand')]:
    directory = root / folder
    ns = lua.table()
    lua.globals()[addon+'NS'] = ns
    for line in (directory / (addon+'.toc')).read_text().splitlines():
        if line.endswith('.lua'):
            load((directory / line.replace(chr(92),'/')).read_text(), addon, ns, line)
lua.execute('''
VC_TEST_fire('PLAYER_LOGIN')
VC_TEST_fire('GUILD_ROSTER_UPDATE')
local v=VillageCommandNS
v.loadRoster()
local g=GuildBankToons.guild()
g.extra.vault="Vault"
g.banks.vault={owner="Vault",bags={[2589]=5},bank={},updated=time()}
GuildForgeDB.recipeInfo.Tailoring={i123={reagents={{id=2589,n=2}}}}
GuildForgeDB.shopping["Tailoring|i123"]=6
BAGS[2589]=4
local plan=GuildForgeAPI.SupplyPlan()
assert(plan.need==12 and plan.packed==4 and plan.ask[2589]==8)
assert(#plan.bundles==1 and plan.missing[2589]==3)
assert(not next(g.requests))
SlashCmdList.VILLAGECOMMAND("briefing")
SlashCmdList.GUILDFORGE("shopping")
assert(GuildForgeNS.bankRequest(plan.ask,"cloth")==1)
assert(GuildBankToonsAPI.Work().incoming[2589]==5)
local revised=GuildForgeAPI.SupplyPlan()
assert(revised.pending==5 and revised.short==3)
GuildBankToonsAPI.OpenWork()
v.update()
''')
print('PASS integrated briefing, shopping, bank request and pending quantities')

lua.execute('''
local api=GuildBankToonsAPI
local g=GuildBankToons.guild()
local plan=GuildForgeAPI.SupplyPlan()
assert(#plan.bundles==0 and plan.missing[2589]==3, "open request reused the same stock")
local v=VillageCommandNS
local ev=assert(v.saveEvent({title="Check-in",t=CLOCK+3600,size=5}))
ev.su[v.nameId("Member3")]={n="Member3",s="h",u=CLOCK}
GROUP={party1={"Member2"}}
local c=v.checkIn(ev)
assert(c.here==1 and #c.extra==1 and #c.missing==1)
assert(c.missing[1].role=="Healer")
local board=v.boardData()
for i=1,2 do
  board.bo[i]={id=i,by="other",bn="Other",title="Cloth",st="o",exp=CLOCK+i*3600,
    qty=3,item=2589,u=CLOCK,cl={[v.myId()]={st="on",u=CLOCK}}}
end
local hunts=v.deliveries()
assert(hunts[1].packed==3 and hunts[2].packed==1)
v.update()
local want={}
for i=1,19 do want[i]=1; g.banks.vault.bags[i]=1 end
local bundles=api.Plan(want)
assert(#bundles==3 and bundles[1].size==8 and bundles[3].size==3)
g.extra.second="Second"
g.banks.second={owner="Second",bags={[3400]=4}}
g.banks.vault.bags[3400]=7
local ids,short=api.Request({[3400]=15},"test")
assert(#ids==2 and short[3400]==4 and api.Work().incoming[3400]==11)
local used=GuildBankToons.requestedToday(GuildBankToons.nameId(g.requests[ids[1]].by))
GuildBankToons.plan().rules.limit=used+8
local made,missing=api.Request(want,"limit")
local balance=0
for _,n in pairs(missing) do balance=balance+n end
assert(#made==1 and balance==11,table.concat({used,#made,balance,GuildBankToons.rule("limit")}," "))
''')
print('PASS check-in, shared stacks, multiple sources, bundle limits and partial refusals')

lua.execute('''
local gf,v=GuildForgeNS,VillageCommandNS
local db=GuildForgeDB
SlashCmdList.GUILDFORGE("list 2 Raid Night")
assert(db.shoppingSlot==2 and GuildForgeAPI.Lists()[2].title=="Raid Night")
db.recipeInfo.Tailoring.i456={reagents={{id=2589,n=1},{id=2589,n=2}}}
db.shopping["Tailoring|i456"]=2
db.shopping["Tailoring|i123"]=2
gf.togglePriority("Tailoring","i456")
local plan=GuildForgeAPI.SupplyPlan()
assert(plan.ready==1 and plan.totalCrafts==4)
assert(plan.crafts["Tailoring|i456"]==1 and plan.crafts["Tailoring|i123"]==0)
gf.togglePriority("Tailoring","i123")
assert(GuildForgeAPI.SupplyPlan().ready==2)
SlashCmdList.GUILDFORGE("list 1")
assert(GuildForgeAPI.PlanFor(2).title=="Raid Night" and db.shoppingSlot==1)
assert(db.shopping["Tailoring|i123"]==6)
local ev=v.upcomingEvents()[1]
v.openBriefing(ev.id)
local function click(text)
  for _,f in ipairs(frames) do
    if f.__text==text and f.__scripts.OnClick and f:IsShown() then f.__scripts.OnClick(f); return end
  end
  error("No button "..text)
end
local function choose(n)
  local btn=v.menu.buttons[n]
  btn.__scripts.OnClick(btn)
end
click("Link supplies")
choose(3)
assert(v.eventPlan(ev).slot==2 and db.shoppingSlot==1)
click("Tanks: —")
choose(3)
assert(v.eventPlan(ev).t==2)
assert(#v.materialConflicts(v.deliveries(),plan)==1)
assert(v.materialConflicts(v.deliveries(),plan)[1].qty==4)
BAGS[2589]=20
assert(#v.materialConflicts(v.deliveries(),GuildForgeAPI.PlanFor(2))==0)
local other=assert(v.saveEvent({title="Second",t=CLOCK+7200,size=10}))
assert(not v.eventPlan(other).slot)
v.openBriefing(other.id)
v.openBriefing(ev.id)
click("Reset plan")
assert(not v.eventPlan(ev).t and not v.eventPlan(ev).slot)
''')
print('PASS named lists, shared reagents, recipe priority, event menus and material conflicts')

lua.execute('''
local api,gv=GuildBankToonsAPI,GuildBankToons
local g=gv.guild()
g.banks.second.bags[100]=10
local function order(id,n,status)
  return {id=id,item=100,count=n,status=status,bank="Second",by="Supplier",updated=CLOCK}
end
local a,b,c=order('r-10-1',4,'open'),order('r-20-1',2,'open'),order('r-30-1',7,'approved')
local rows=gv.coverage({b,a,c})
assert(rows[c.id].short==0 and rows[a.id].missing[100]==1 and rows[b.id].short==2)
assert(g.banks.second.bags[100]==10)
local gold=order('g-10-1',4,'open')
gold.item=0
g.banks.second.gold=35000
assert(gv.coverage({gold})[gold.id].missing[0]==1)
a.bank="Unreported"
assert(gv.coverage({a})[a.id].unknown)
a.items={[100]=10,[101]=9,[102]=8,[103]=7}
assert(gv.requestMatches(a,"103"))
local work=api.Work()
assert(#work.deliveries>0)
local r=g.requests[next(g.requests)]
local stale={id=r.id,status=r.status,updated=r.updated-1}
assert(not gv.setRequestStatus(stale,'cancelled') and g.requests[r.id]==r)
for _,filter in ipairs({"inbox","short","work"}) do
  SlashCmdList.GUILDBANKTOONS(filter)
  gv.refreshRequests()
  assert(GuildBankToonsDB.ui.reqFilter==filter)
end
''')
print('PASS reservation priority, shortage quantities, gold, missing snapshots, full bundle search and stale clicks')

lua.execute('''
function press(title)
  for _,f in ipairs(frames) do
    if f.__text==title and f.__scripts.OnClick and f:IsShown() then
      f.__scripts.OnClick(f,'LeftButton')
      return
    end
  end
  error("Button not found "..title)
end
local v=VillageCommandNS
SlashCmdList.VILLAGECOMMAND('agenda')
local week=v.weekPlan(0,'all')
assert(#week.days==7 and week.count==2 and week.going==2)
local ev=v.upcomingEvents()[1]
local digest=v.boardDigest()
v.openBriefing(ev.id)
press("Pin event")
press("[ ] Consumables")
assert(v.eventPlan(ev).pin and v.eventPlan(ev).checks[2])
assert(digest==v.boardDigest(),"personal plans must stay local")
local count=0
for _,d in ipairs(v.weekPlan(0,'pin').days) do
  for _,r in ipairs(d.entries) do count=count+1; assert(r.ev==ev and r.checked==1) end
end
assert(count==1)
press("Agenda")
press("Next week")
press("Today")
local nextEvent=v.saveEvent({title="Later",t=CLOCK+8*86400,size=5})
assert(v.weekPlan(1,'all').count==1)
v.signUp(nextEvent.id,"m")
assert(v.weekPlan(1,'reply').unanswered==1)
v.openBriefing(ev.id)
press("Link supplies")
local slotButton=v.menu.buttons[3]
slotButton.__scripts.OnClick(slotButton)
assert(v.eventPlan(ev).slot==2)
assert(VillageCommandAPI.HuntItems()[2589]==6)
''')
print('PASS agenda week boundaries, pins, private checklists, signup filters and hunt totals')

lua.execute('''
local d,gf=GuildForgeDB,GuildForgeNS
GuildForgeAPI.OpenList(2)
local before=d.shopping["Tailoring|i123"]
press("Save kit")
press("×5")
assert(d.shopping["Tailoring|i123"]==5*before)
press("×2")
assert(d.shopping["Tailoring|i123"]==2*before)
press("Undo")
assert(d.shopping["Tailoring|i123"]==5*before)
press("×1")
assert(d.shopping["Tailoring|i123"]==before)
GuildForgeAPI.OpenList(1)
assert(not gf.kitAction(2))
assert(d.shopping["Tailoring|i123"]==6 and GuildForgeAPI.PlanFor(2).need==10)
''')
print('PASS saved kit scaling, undo, list isolation and linked list preview')

lua.execute('''
local gv,api=GuildBankToons,GuildBankToonsAPI
local g=gv.guild()
g.requests={}
gv.plan().rules.limit=0
g.banks.vault.bags[2589]=8
g.banks.second.bags[2589]=3
BAGS[2589]=3
assert(gv.setSupplyTarget(2589,2))
assert(not gv.setSupplyTarget(2589,-3))
assert(gv.supplyPlan('keep').goal==2 and gv.supplyPlan('hunt').goal==6)
assert(gv.supplyPlan('craft',2).goal==10)
local plan=gv.supplyPlan('all',2)
assert(plan.goal==18 and plan.packed==3 and plan.order==11 and plan.gather==4)
assert(#plan.bundles==2 and not next(g.requests))
assert(gv.supplyPlan('all',2,{[2589]=true}).order==0)
press("Plan supplies")
assert(GuildBankToonsDB.ui.mode=="supplies" and GuildForgeDB.shoppingSlot==1)
press("Review order")
BAGS[2589]=10
press("Confirm requests")
assert(not next(g.requests),"stale bag counts must not send")
press("Review order")
g.banks.vault.bags[2589]=6
press("Confirm requests")
assert(not next(g.requests),"source changes must invalidate review")
gv.plan().rules.limit=7
assert(gv.supplyPlan('all',2).blocked)
gv.plan().rules.limit=0
gv.refreshSupplies()
press("Review order")
assert(not next(g.requests))
press("Confirm requests")
assert(api.Incoming()[2589]==8,tostring(api.Incoming()[2589]))
local updated=gv.supplyPlan("all",2)
assert(updated.waiting==8 and updated.order==0 and updated.gather==0)
assert(gv.setSupplyTarget(2589,0) and not next(gv.supplyTargets()))
press("Open list")
assert(GuildForgeDB.shoppingSlot==2)
press("Review in GuildHold")
assert(GuildBankToonsDB.ui.mode=="supplies")
''')
print('PASS combined order, stale stock, daily limit, explicit confirmation, pending deductions and round trip')

lua.execute('''
local v=VillageCommandNS
local ev=v.upcomingEvents()[1]
local hash=v.boardDigest()
v.openBriefing(ev.id)
press('Copy next week')
local draft=v.eventDialog.spec
assert(not draft.id and draft.kind==ev.kind and v.eventDialog.name:GetText()==ev.title)
assert(date('%Y%m%d',draft.day)==date('%Y%m%d',ev.t+7*86400))
assert(v.boardDigest()==hash)
v.eventDialog:Hide()
local gf,vc=GuildForgeAPI,VillageCommandAPI
GuildForgeAPI,VillageCommandAPI=nil,nil
local gv=GuildBankToons
assert(gv.setSupplyTarget(2589,13))
GuildBankToonsAPI.OpenSupplies()
local alone=gv.supplyPlan("all")
assert(alone.goal==13 and alone.packed==10)
GuildForgeAPI,VillageCommandAPI=gf,vc
assert(gv.setSupplyTarget(2589,0))
local before=#frames
for i=1,12 do
  v.selectTab('agenda')
  v.openBriefing(ev.id)
  GuildForgeAPI.OpenList(2)
  GuildBankToonsAPI.OpenSupplies('all',2)
  if i==2 then before=#frames end
end
assert(#frames==before,"unexpected frame growth on repeated navigation")
''')
print('PASS next-week draft, standalone GuildHold and frame reuse on repeated navigation')
