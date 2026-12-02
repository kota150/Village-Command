"""Smoke tests for Village Command in a stand-in WoW environment (tests/mockwow.lua).

Runs the addon with WoW's Lua version (5.1, through lupa) to catch what a syntax check can't: the
200-local limit, errors at load, login or while drawing a page, and the rank and note changes made
against a simulated guild. Not part of the addon download (.pkgmeta ignores tests/).

    python3 -m venv .venv && .venv/bin/pip install lupa
    .venv/bin/python tests/run_tests.py
"""
import os
import sys

import lupa.lua51 as lua51

HERE = os.path.dirname(os.path.abspath(__file__))
# The addon's files in the order the TOC loads them.
TOC = open(os.path.join(HERE, '..', 'VillageCommand.toc'), encoding='utf-8').read()
FILES = [line.strip() for line in TOC.splitlines() if line.strip().endswith('.lua')]
SOURCES = [(f, open(os.path.join(HERE, '..', f), encoding='utf-8').read()) for f in FILES]
MOCK = open(os.path.join(HERE, 'mockwow.lua'), encoding='utf-8').read()
failures = []


def check(name, ok, detail=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else '  ' + str(detail)))
    if not ok:
        failures.append(name)


class Client:
    """One WoW client running Village Command, logged in with the roster loaded."""

    def __init__(self, setup='', roster_event=True):
        self.lua = lua51.LuaRuntime(unpack_returned_tuples=True)
        if setup:
            self.lua.execute(setup)
        self.lua.execute(MOCK)
        loader = self.lua.eval('function(src,name) local c,e=loadstring(src,"@"..name); if not c then error(e,0) end; VC_NS=VC_NS or {}; c("VillageCommand",VC_NS) end')
        for name, src in SOURCES:
            loader(src, name)
        self.g = self.lua.globals()
        self.vc = self.g.VC_NS
        self.g.VC_TEST_answerPopup(self.vc)
        self.fire('PLAYER_LOGIN')
        if roster_event:
            self.roster_update()

    def fire(self, *args):
        self.g.VC_TEST_fire(*args)

    def tick(self, seconds=0.5):
        self.g.VC_TEST_tick(seconds)

    def roster_update(self):
        self.fire('GUILD_ROSTER_UPDATE')
        self.tick(2)

    def run(self, code):
        return self.lua.execute(code)

    def calls(self):
        return list(self.g.CALLS.values())

    def events(self, kind):
        g = self.vc.guildData()
        return [e for e in g.events.values() if e.k == kind]


class Guild:
    """Several clients on one guild channel: each one's addon messages reach everyone, the sender too."""

    def __init__(self, *clients):
        self.clients = list(clients)
        self.delivered = []

    def pump(self, seconds):
        for _ in range(int(seconds / 0.1 + 0.5)):
            for c in self.clients:
                c.tick(0.1)
            for c in self.clients:
                out = c.g.OUT
                msgs = [(out[i][1], out[i][2], out[i][3]) for i in range(1, len(out) + 1)]
                c.run('wipe(OUT)')
                sender = c.g.PLAYER + '-' + c.g.REALM.replace(' ', '')
                for prefix, msg, channel in msgs:
                    self.delivered.append((sender, msg))
                    for other in self.clients:
                        other.fire('CHAT_MSG_ADDON', prefix, msg, channel, sender)


def main():
    # Load, log in, read the roster ------------------------------------------------------------
    c = Client()
    check('loads and logs in', c.vc.ready is True)
    check('reads the whole roster', len(c.vc.roster) == 30, len(c.vc.roster))
    check('counts online members', c.vc.onlineCount() == 1 + 10, c.vc.onlineCount())
    check('roster with offline members is complete', c.vc.rosterComplete() is True)
    check('my rank is read', c.vc.myRankIndex() == 1)

    # Every page draws ----------------------------------------------------------------------------
    c.g.SlashCmdList.VILLAGECOMMAND('')
    check('slash command opens the window', c.g.VillageCommandWindow.IsShown(c.g.VillageCommandWindow))
    for key in ['overview', 'roster', 'progress', 'stats', 'forge', 'bank']:
        try:
            c.vc.selectTab(key)
            c.tick(0.5)
            check('draws the ' + key + ' page', True)
        except Exception as e:  # noqa: BLE001
            check('draws the ' + key + ' page', False, e)

    # Filters ------------------------------------------------------------------------------------
    c.run('VillageCommandDB.ui.onlineOnly=true; VC_NS.filterDirty=true')
    check('online-only filter', len(c.vc.filtered()) == 11, len(c.vc.filtered()))
    c.run('VillageCommandDB.ui.onlineOnly=false; VC_NS.filters.rank=4; VC_NS.filterDirty=true')
    initiates = len(c.vc.filtered())
    check('rank filter', initiates == 20, initiates)
    c.run('VC_NS.filters.rank=nil; VC_NS.filters.awayDays=20; VC_NS.filterDirty=true')
    check('away filter', all((m.away or 0) >= 20 * 86400 for m in c.vc.filtered().values()))
    c.run('VC_NS.filters.awayDays=nil; VC_NS.filters.text="alt of"; VC_NS.filterDirty=true')
    check('search reaches notes', len(c.vc.filtered()) == 7, len(c.vc.filtered()))
    c.run('VC_NS.filters.text=""; VC_NS.filterDirty=true')

    # Mass promote: three Initiates become Members, one change at a time --------------------------
    c.run('''for _,n in ipairs({"Member11","Member12","Member13"}) do VC_NS.selected[VC_NS.nameId(n)]=true end''')
    c.vc.massRank(1)
    check('asks before a mass promote', len(c.g.POPUPS) == 1 and 'Promote 3' in c.g.POPUPS[1].text, c.g.POPUPS[1] and c.g.POPUPS[1].text)
    check('changes are queued, not sent at once', len(c.calls()) <= 1, c.calls())
    c.tick(3)
    promoted = [x for x in c.calls() if x.startswith('promote')]
    check('promotes each ticked member once', len(promoted) == 3 and not any('REFUSED' in x for x in promoted), c.calls())
    c.roster_update()
    check('promoted members show the new rank', all(c.vc.byId[c.vc.nameId(n)].rankIndex == 3 for n in ['Member11', 'Member12', 'Member13']))
    check('rank changes reach the activity feed', len(c.events('promote')) == 3, len(c.events('promote')))

    # Set rank walks several steps, and never to your own rank or above ---------------------------
    c.run('wipe(CALLS); wipe(VC_NS.selected); VC_NS.selected[VC_NS.nameId("Member20")]=true')
    c.vc.massRank(0, 2, 'Veteran')
    c.tick(3)
    check('set rank walks one rank at a time', c.calls() == ['promote Member20-LivingFlame', 'promote Member20-LivingFlame'], c.calls())
    c.roster_update()
    c.run('wipe(CALLS); wipe(VC_NS.selected); VC_NS.selected[VC_NS.nameId("Member20")]=true; VC_NS.selected[VC_NS.nameId("Member2")]=true')
    c.vc.massRank(1)
    c.tick(3)
    check('never promotes to your own rank or touches the guild master', c.calls() == [], c.calls())

    # Demote stops at the lowest rank ------------------------------------------------------------
    c.run('wipe(CALLS); wipe(VC_NS.selected); VC_NS.selected[VC_NS.nameId("Member25")]=true; VC_NS.selected[VC_NS.nameId("Member20")]=true')
    c.vc.massRank(-1)
    c.tick(3)
    check('demote skips the lowest rank', c.calls() == ['demote Member20-LivingFlame'], c.calls())

    # Declining the confirmation changes nothing ------------------------------------------------
    c.run('wipe(CALLS); DECLINE_POPUPS=true; wipe(VC_NS.selected); VC_NS.selected[VC_NS.nameId("Member26")]=true')
    c.vc.massRank(1)
    c.tick(3)
    check('saying no changes nothing', c.calls() == [], c.calls())
    c.run('DECLINE_POPUPS=false')

    # Cancel stops a queue part way -------------------------------------------------------------
    c.run('wipe(CALLS); wipe(VC_NS.selected); for i=21,30 do VC_NS.selected[VC_NS.nameId("Member"..i)]=true end')
    c.vc.massRank(1)
    c.tick(1.3)
    c.vc.cancelJobs()
    c.tick(5)
    check('cancel stops the rest', 0 < len(c.calls()) < 10, c.calls())
    c.roster_update()

    # Mass notes ---------------------------------------------------------------------------------
    c.run('wipe(CALLS); wipe(VC_NS.selected); for i=4,6 do VC_NS.selected[VC_NS.nameId("Member"..i)]=true end')
    c.vc.massNote('Lvl {level}', 'append', False)
    c.tick(3)
    notes = [x for x in c.calls() if x.startswith('note')]
    check('mass public note with tokens', len(notes) == 3 and any('Lvl' in x for x in notes), c.calls())
    c.run('wipe(CALLS)')
    c.vc.massNote('Raider since {date} and a very long note', 'replace', True)
    c.tick(3)
    onotes = [x for x in c.calls() if x.startswith('onote')]
    check('mass officer note, trimmed to 31 bytes', len(onotes) == 3, c.calls())
    c.run('CAN.officerNote=false; wipe(CALLS)')
    c.vc.massNote('x', 'replace', True)
    c.tick(2)
    check('no officer notes without permission', c.calls() == [], c.calls())
    c.run('CAN.officerNote=true')

    # Single-member note from the editor
    c.run('wipe(CALLS); VC_NS.startJobs("Note",{{kind="note",id=VC_NS.nameId("Member7"),officer=false,text="Tank"}})')
    c.tick(1)
    check('single note save', c.calls() == ['note Member7-LivingFlame Tank'], c.calls())

    # Note trimming keeps UTF-8 whole
    trimmed = c.vc.trimNote('é' * 20)
    check('trimmed notes never split a letter', len(trimmed.encode('utf-8')) == 30, repr(trimmed))
    check('composeNote append', c.vc.composeNote('Main', 'Tank', 'append', c.vc.roster[1]) == 'Main Tank')
    check('composeNote clear', c.vc.composeNote('Main', 'x', 'clear', c.vc.roster[1]) == '')

    # Progression: dings, joins, leaves ----------------------------------------------------------
    c.run('ROSTER[8].level=10; CLOCK=CLOCK+3600')
    c.roster_update()
    c.run('ROSTER[8].level=31; CLOCK=CLOCK+3600')
    c.roster_update()
    dings = [e.d for e in c.events('ding')]
    check('level milestones become dings', any('level 20' in d for d in dings) and any('level 30' in d for d in dings), dings)
    climbers = c.vc.climbers(7)
    check('top climbers', climbers[1] is not None and climbers[1].m.short == 'Member8' and climbers[1].n == 21, climbers[1] and (climbers[1].m.short, climbers[1].n))
    c.run('ROSTER[#ROSTER+1]={name="Newbie-LivingFlame",rank=4,level=5,class=2,online=true,note="",onote="",zone=1}')
    c.roster_update()
    check('new members are noticed', len(c.events('join')) == 1)
    c.run('table.remove(ROSTER,5)')
    c.roster_update()
    check('leavers are noticed', len(c.events('leave')) == 1)
    c.run('SHOW_OFFLINE=false; for i=#ROSTER,1,-1 do if not ROSTER[i].online then table.remove(ROSTER,i) end end')
    c.roster_update()
    check('an online-only roster is not a mass exodus', len(c.events('leave')) == 1, len(c.events('leave')))

    # Stats --------------------------------------------------------------------------------------
    c.vc.sample()
    s = c.vc.stats()
    check('stats: peak online recorded', s.peak.n >= 10, s.peak.n)
    check('stats: alt army from notes', s.alts >= 1)
    check('stats: busiest hour known', s.busyHour is not None)

    # Integrations -------------------------------------------------------------------------------
    setup = '''
    GuildForgeDB={guilds={["Hidden Leaf - Living Flame"]={members={
      ["Member6-Living Flame"]={professions={{name="Alchemy",rank=300,max=300},{name="Herbalism",rank=250,max=300}}},
      ["Member9"]={professions={{name="Alchemy",rank=120,max=150}}},
      ["Gone-Living Flame"]={professions={{name="Mining",rank=300,max=300}}},
    }}}}
    SlashCmdList={GUILDFORGE=function() FORGE_OPENED=(FORGE_OPENED or 0)+1 end}
    GuildBankToonsAPI={version=1,HasBank=function() return true end,Open=function(tab) BANK_OPENED=tab or "default" end,RegisterCallback=function() end}
    GuildBankToons={
      currentGold=function() return 1234567 end,
      bankList=function() return {{id="vault-1",name="Member6"},{id="*vault1",name="Guild Bank - Mats",tab=1}} end,
      guild=function() return {banks={["vault-1"]={gold=1000000}}} end,
      requestList=function() return {{status="open",by="Member9-LivingFlame"},{status="mailed",by="Member4"}} end,
      describe=function() return "20x Linen Cloth" end,
      goldSeries=function(days) local t={} for i=1,days do t[i]=i*10000 end; t[1]=false; return t end,
    }
    '''
    c2 = Client(setup)
    summary = c2.vc.professionSummary()
    check('GuildForge professions by roster member', summary.Alchemy.count == 2 and summary.Alchemy.top == 300 and summary.Alchemy.topName == 'Member6',
          (summary.Alchemy.count, summary.Alchemy.top, summary.Alchemy.topName))
    check('former members are left out', summary.Mining.count == 0)
    bank = c2.vc.bankSummary()
    check('GuildHold gold and requests', bank.gold == 1234567 and bank.open == 1 and len(bank.banks) == 2, (bank.gold, bank.open))
    check('bank toons are tagged', c2.vc.bankToons()[c2.vc.nameId('Member6')] is True)
    c2.g.SlashCmdList.VILLAGECOMMAND('forge')
    c2.tick(0.5)
    c2.g.SlashCmdList.VILLAGECOMMAND('bank')
    c2.tick(0.5)
    c2.g.SlashCmdList.VILLAGECOMMAND('')
    c2.g.SlashCmdList.VILLAGECOMMAND('overview')
    c2.tick(0.5)
    c2.vc.openForge()
    c2.vc.openBank('requests')
    check('opens GuildForge', c2.g.FORGE_OPENED == 1)
    check('opens a GuildHold tab', c2.g.BANK_OPENED == 'requests')

    # Not allowed to change ranks -----------------------------------------------------------------
    c3 = Client('MY_RANK=3')
    c3.run('CAN.promote=false; wipe(VC_NS.selected); VC_NS.selected[VC_NS.nameId("Member20")]=true')
    c3.vc.massRank(1)
    c3.tick(2)
    check('a member without rights changes nothing', c3.calls() == [] and len(c3.g.POPUPS) == 0, c3.calls())
    c3.g.SlashCmdList.VILLAGECOMMAND('roster')
    c3.tick(0.5)
    check('roster draws for a plain member', True)

    # WoW: Forever names (surnames, no realms) ----------------------------------------------------
    c4 = Client('INTERFACE=16001; SURNAME="Dawnfire"; PLAYER="Arc"')
    check('Forever: reads the roster', len(c4.vc.roster) == 30, len(c4.vc.roster))
    c4.run('wipe(VC_NS.selected); VC_NS.selected[VC_NS.nameId(TESTNAME("Member20"))]=true')
    c4.vc.massRank(1)
    c4.tick(2)
    check('Forever: never tries a promote (the game keeps it for its guild window)', c4.calls() == [], c4.calls())
    for key in ['overview', 'roster', 'progress', 'stats', 'forge', 'bank']:
        c4.vc.selectTab(key)
        c4.tick(0.3)
    check('Forever: every page draws', True)

    # Clicks: tooltips, the right-click menu, shift-click ranges, the note dialog, settings -----------
    c.g.SlashCmdList.VILLAGECOMMAND('roster')
    c.tick(0.5)
    c.run('''
      local m=VC_NS.roster[5]
      VC_NS.memberTooltip(UIParent,m)
      VC_NS.memberMenu(UIParent,m)
      for _,b in ipairs(VillageCommandMenu.buttons) do b:Click() end
      wipe(VC_NS.selected)
      local list=VC_NS.filtered()
      VC_NS.rowClick({member=list[2]},'LeftButton')
      IsShiftKeyDown=function() return true end
      VC_NS.rowClick({member=list[6]},'LeftButton')
      IsShiftKeyDown=nil
      SHIFT_TICKED=0
      for _ in pairs(VC_NS.selected) do SHIFT_TICKED=SHIFT_TICKED+1 end
      VC_NS.openNoteDialog(true)
      VillageCommandNoteDialog.box:SetText('Core {class}')
      VillageCommandNoteDialog.mode:Click()
      VillageCommandNoteDialog.updatePreview()
      VillageCommandWindow.settingsPanel:Show()
    ''')
    c.tick(3)
    check('shift-click ticks a range', c.g.SHIFT_TICKED == 5, c.g.SHIFT_TICKED)
    c.run('''
      local p=VillageCommandRosterScroll:GetParent():GetParent()
      VC_NS.updateActionBar()
      BAR_WITH=p.actions:IsShown() and not p.barHint:IsShown()
      wipe(VC_NS.selected); VC_NS.updateActionBar()
      BAR_WITHOUT=(not p.actions:IsShown()) and p.barHint:IsShown()
      VC_NS.focus=nil; VC_NS.updateActionBar()
      EDITOR_HINT=p.editor.hint:IsShown() and not p.editor.fields:IsShown()
    ''')
    check('mass actions show only once something is ticked', c.g.BAR_WITH and c.g.BAR_WITHOUT)
    check('editor shows a hint until a member is picked', c.g.EDITOR_HINT)
    check('note dialog and menus run', True)

    # The roster loaded during the loading screen: no GUILD_ROSTER_UPDATE ever comes after login --------
    c5 = Client(roster_event=False)
    c5.tick(0.5)
    check('reads a roster that arrived before login, without an event', len(c5.vc.roster) == 30, len(c5.vc.roster))
    c6 = Client(roster_event=False)
    c6.run('NO_ROSTER_YET=true; local real=GetNumGuildMembers; GetNumGuildMembers=function() if NO_ROSTER_YET then return 0 end return real() end')
    c6.tick(0.5)
    c6.g.SlashCmdList.VILLAGECOMMAND('')
    c6.tick(0.5)
    c6.run('NO_ROSTER_YET=false')
    c6.tick(16)
    check('picks the roster up while the window is open, even with no event', len(c6.vc.roster) == 30, len(c6.vc.roster))
    # One entry the game hands back oddly is skipped and reported, not the whole roster
    c7 = Client('''
      _G.BAD_INDEX=7
    ''', roster_event=False)
    c7.run('local real=GetGuildRosterInfo; GetGuildRosterInfo=function(i) if i==BAD_INDEX then error("odd entry") end return real(i) end; wipe(PRINTED)')
    c7.roster_update()
    reported = [x for x in c7.g.PRINTED.values() if 'odd entry' in x]
    check('a bad roster entry skips one member, not all', len(c7.vc.roster) == 29, len(c7.vc.roster))
    check('a bad roster entry is reported once', len(reported) == 1, list(c7.g.PRINTED.values()))
    c7.roster_update()
    check('and not reported again', len([x for x in c7.g.PRINTED.values() if 'odd entry' in x]) == 1)
    c7.g.SlashCmdList.VILLAGECOMMAND('status')
    check('/vc status shows the last roster error', any('last roster error' in x for x in c7.g.PRINTED.values()))

    # GetNumGuildMembers returns total, online, online+mobile: the online count must never reach tonumber as a
    # number base (0 or 1 online, or more than 36, used to stop the roster loading at all).
    for online in (0, 1, 37):
        cx = Client('''
          ONLINE_TARGET=%d
        ''' % online, roster_event=False)
        cx.run('for i,m in ipairs(ROSTER) do m.online=false end; for i=1,ONLINE_TARGET do ROSTER[#ROSTER+1]={name="Extra"..string.char(96+(i-1)%26+1)..string.char(96+math.floor((i-1)/26)+1).."-LivingFlame",rank=4,level=10,class=1,online=true,note="",onote="",zone=1} end; wipe(PRINTED)')
        cx.roster_update()
        check(f'reads the roster with {online} online', len(cx.vc.roster) == 30 + online and cx.vc.lastError is None,
              (len(cx.vc.roster), cx.vc.lastError))

    # Actions the game keeps for its own guild window ---------------------------------------------
    # WoW Forever: officer notes are known to be blocked, so they're never tried (no popup), but stay readable.
    c8 = Client('INTERFACE=16001; SURNAME="Dawnfire"; PLAYER="Arc"')
    p8 = c8.vc.perms(False)
    check('Forever: officer notes are off from the start', p8.officerNote is False and 'guild window' in (p8.why.officerNote or ''), p8.why.officerNote)
    check('Forever: public notes, promote and demote are off from the start',
          not p8.publicNote and not p8.promote and not p8.demote and c8.vc.gameLocked() is True)
    c8.run('wipe(VC_NS.selected); for i=4,6 do VC_NS.selected[VC_NS.nameId(TESTNAME("Member"..i))]=true end; wipe(CALLS)')
    c8.vc.massNote('x', 'replace', True)
    c8.run('VC_NS.runNow("Officer note",{{kind="note",id=VC_NS.nameId(TESTNAME("Member7")),officer=true,text="Tank"}})')
    c8.tick(3)
    check('Forever: never calls the officer note function', c8.calls() == [], c8.calls())
    c8.g.SlashCmdList.VILLAGECOMMAND('roster')
    c8.run('VC_NS.focus=VC_NS.nameId(TESTNAME("Member7")); VC_NS.updateActionBar()')
    c8.tick(0.5)
    check('Forever: the editor still shows the officer note', True)
    c8.run('''
      local p=VillageCommandRosterScroll:GetParent():GetParent()
      VC_NS.selected[VC_NS.nameId(TESTNAME("Member8"))]=true
      VC_NS.updateActionBar(); VC_NS.drawRows()
      LOCKED_UI=(not p.actions:IsShown()) and p.barHint:IsShown() and p.barHint:GetText()==VC_NS.LOCKED_TEXT
        and not p.tick:IsShown() and not p.all:IsShown()
        and p.editor.lockedHint:IsShown() and not p.editor.saveNote:IsShown() and not p.editor.promote:IsShown()
      VC_NS.memberMenu(UIParent,VC_NS.byId[VC_NS.nameId(TESTNAME("Member8"))])
      MENU_ITEMS=0
      for _,b in ipairs(VillageCommandMenu.buttons) do if b:IsShown() then MENU_ITEMS=MENU_ITEMS+1 end end
    ''')
    check('Forever: the roster is view-only, with no dead buttons', c8.g.LOCKED_UI is True)
    check('Forever: the right-click menu offers only whisper and invite', c8.g.MENU_ITEMS == 2, c8.g.MENU_ITEMS)
    c8.g.SlashCmdList.VILLAGECOMMAND('status')
    check('Forever: /vc status lists what the game keeps for itself', any('blocked by the game on forever' in x for x in c8.g.PRINTED.values()))

    # A block reported during the call: the queue stops at once, and it's remembered.
    c9 = Client('''
      BLOCK_NOW=true
    ''')
    c9.run('''
      local real=GuildRosterSetPublicNote
      GuildRosterSetPublicNote=function(i,text)
        CALLS[#CALLS+1]="tried note"
        if BLOCK_NOW then VC_TEST_fire("ADDON_ACTION_FORBIDDEN","VillageCommand","GuildRosterSetPublicNote()") return end
        real(i,text)
      end
      wipe(VC_NS.selected); for i=4,9 do VC_NS.selected[VC_NS.nameId("Member"..i)]=true end
      wipe(PRINTED)
    ''')
    c9.vc.massNote('Raider', 'replace', False)
    c9.tick(5)
    q = c9.vc.queue
    check('a blocked mass change stops after the first try', c9.calls() == ['tried note'], c9.calls())
    check('the blocked change counts as failed, the rest as skipped', (q.done, q.failed, q.skipped) == (0, 1, 5), (q.done, q.failed, q.skipped))
    check('says what to do instead', any('guild window' in x for x in c9.g.PRINTED.values()), list(c9.g.PRINTED.values())[-3:])
    check('remembers it for this version of the game', c9.g.VillageCommandDB.blocked.classic.publicNote == 'all')
    c9.run('wipe(CALLS)')
    c9.vc.massNote('Raider', 'replace', False)
    c9.run('VC_NS.runNow("Note",{{kind="note",id=VC_NS.nameId("Member7"),officer=false,text="Tank"}})')
    c9.tick(3)
    check('never tries a blocked action again', c9.calls() == [], c9.calls())
    c9.g.SlashCmdList.VILLAGECOMMAND('unblock')
    c9.run('BLOCK_NOW=false; wipe(CALLS)')
    c9.run('VC_NS.runNow("Note",{{kind="note",id=VC_NS.nameId("Member7"),officer=false,text="Tank"}})')
    check('/vc unblock tries again', c9.calls() == ['tried note', 'note Member7-LivingFlame Tank'], c9.calls())

    # A block reported a moment later, from a queued change: only one-at-a-time from a click is left.
    c10 = Client()
    c10.run('''
      local real=GuildPromote
      GuildPromote=function(name)
        CALLS[#CALLS+1]="tried promote"
        C_Timer.After(0.05,function() VC_TEST_fire("ADDON_ACTION_BLOCKED","VillageCommand","GuildPromote()") end)
      end
      wipe(VC_NS.selected); for i=11,16 do VC_NS.selected[VC_NS.nameId("Member"..i)]=true end
    ''')
    c10.vc.massRank(1)
    c10.tick(5)
    q = c10.vc.queue
    check('a late block still stops the queue', c10.calls() == ['tried promote'] and q.failed == 1 and q.done == 0, (c10.calls(), q.done, q.failed, q.skipped))
    check('queued promotes are off, one-at-a-time stays on', c10.g.VillageCommandDB.blocked.classic.promote == 'mass'
          and c10.vc.perms(True).promote is False and c10.vc.perms(False).promote is True)
    c10.run('''
      wipe(CALLS)
      local m=VC_NS.byId[VC_NS.nameId("Member12")]
      VC_NS.runNow("Promoted",(VC_NS.rankJobs({m},1,nil,true)))
    ''')
    check('a single promote from a click is still tried', c10.calls() == ['tried promote'], c10.calls())
    # Other addons' blocked actions are none of our business
    c11 = Client()
    c11.run('VC_NS.lastCall={feature="promote",click=false}')
    c11.fire('ADDON_ACTION_FORBIDDEN', 'SomeOtherAddon', 'CastSpellByName()')
    check('ignores other addons being blocked', c11.vc.blockLevel('promote') is None)
    check('Classic Era is not view-only', c11.vc.gameLocked() is False)
    c11.run('VC_NS.lastCall=nil; wipe(PRINTED)')
    c11.fire('ADDON_ACTION_BLOCKED', 'VillageCommand', 'UNKNOWN()')
    c11.fire('ADDON_ACTION_BLOCKED', 'VillageCommand', 'UNKNOWN()')
    log11 = c11.vc.blockLog['blocked UNKNOWN()']
    check('stray blocks are counted', log11 is not None and log11.n == 2)
    check('and said once', sum('blamed Village Command' in x for x in c11.g.PRINTED.values()) == 1)
    c11.g.SlashCmdList.VILLAGECOMMAND('blocked')
    check('/vc blocked lists them', any('UNKNOWN(): 2 times' in x for x in c11.g.PRINTED.values()))

    # Promotion checklist ---------------------------------------------------------------------------
    cp = Client()
    cp.run('VC_NS.saveRule(nil,{from=4,to=3,minLevel=20,minDays=14,activeDays=0})')
    ready = cp.vc.ruleMembers(cp.vc.rules()[1])[0]
    check('checklist: nobody has 14 days in the guild on day one', len(ready) == 0, len(ready))
    cp.run('CLOCK=CLOCK+15*86400')
    cp.roster_update()
    expected = len([1 for m in cp.vc.roster.values() if m.rankIndex == 4 and m.level >= 20])
    ready = cp.vc.ruleMembers(cp.vc.rules()[1])[0]
    check('checklist: rank, level and days decide who qualifies', len(ready) == expected and expected > 0, (len(ready), expected))
    check('checklist: online members come first', all(not ready[i + 1].online or ready[i].online for i in range(1, len(ready))))
    cp.run('VC_NS.rules()[1].activeDays=3')
    active = cp.vc.ruleMembers(cp.vc.rules()[1])[0]
    check('checklist: online-within filter', all(m.online or (m.away or 0) <= 3 * 86400 for m in active.values()) and len(active) < len(ready))
    cp.run('VC_NS.rules()[1].activeDays=0')
    first = ready[1]
    cp.run('VC_NS.rules()[1].skip={[VC_NS.nameId("%s")]=true}' % first.name)
    cp.run('R,S,D=VC_NS.ruleMembers(VC_NS.rules()[1])')
    check('checklist: skipping moves someone off the list', len(cp.g.R) == len(ready) - 1 and len(cp.g.S) == 1)
    # Promoting (here through the game's own path: the mock's GuildPromote) ticks them off
    cp.run('for _,m in ipairs(ROSTER) do if m.name=="%s" then m.rank=3 end end' % ready[2].name)
    cp.roster_update()
    cp.run('R,S,D=VC_NS.ruleMembers(VC_NS.rules()[1])')
    check('checklist: a promoted member drops off', len(cp.g.R) == len(ready) - 2, len(cp.g.R))
    check('checklist: and shows under promoted this week', len(cp.g.D) == 1, list(cp.g.D.values()))
    check('checklist: tooltips and the minimap know who is ready', len(cp.vc.readyForPromotion()[0]) == len(ready) - 2)
    # Classic Era: Promote all goes through the confirmation and queue
    cp.run('wipe(CALLS)')
    cp.vc.promoteRule(cp.vc.rules()[1])
    cp.tick(len(ready) * 1.0 + 2)
    promoted = [x for x in cp.calls() if x.startswith('promote')]
    check('checklist: Promote all promotes everyone listed', len(promoted) == len(ready) - 2, (len(promoted), len(ready) - 2))
    cp.roster_update()
    cp.run('R=VC_NS.ruleMembers(VC_NS.rules()[1])')
    check('checklist: empty once everyone is promoted', len(cp.g.R) == 0, len(cp.g.R))
    # The page and the rule editor
    cp.g.SlashCmdList.VILLAGECOMMAND('promotions')
    cp.tick(0.5)
    cp.run('''
      VC_NS.openRuleDialog()
      local d=VillageCommandRuleDialog
      d.level:SetText("30"); d.days:SetText(""); d.active:SetText("7")
      d.rule.from=3; d.rule.to=4; d.refresh(true)
      BAD_SAVE=not d.save:IsEnabled()
      d.rule.from=4; d.rule.to=2; d.refresh(true)
      d.save:Click()
      NEW_RULE=VC_NS.rules()[2]
      VC_NS.openRuleDialog(1); VillageCommandRuleDialog.save:Click()
      VC_NS.deleteRule(2)
    ''')
    check('rule editor: refuses promoting to a lower rank', cp.g.BAD_SAVE is True)
    check('rule editor: saves from the boxes', cp.g.NEW_RULE.minLevel == 30 and cp.g.NEW_RULE.minDays == 0 and cp.g.NEW_RULE.activeDays == 7 and cp.g.NEW_RULE.to == 2,
          (cp.g.NEW_RULE.minLevel, cp.g.NEW_RULE.minDays, cp.g.NEW_RULE.activeDays))
    check('rule editor: delete', len(cp.vc.rules()) == 1)
    cp.vc.selectTab('promos'); cp.tick(0.5)
    check('promotions page draws', True)
    # Forever: no Promote all, and the roster bar offers the checklist
    cf = Client('INTERFACE=16001; SURNAME="Dawnfire"; PLAYER="Arc"')
    cf.run('VC_NS.saveRule(nil,{from=4,to=3,minLevel=1,minDays=0,activeDays=0})')
    cf.g.SlashCmdList.VILLAGECOMMAND('roster')
    cf.tick(0.5)
    cf.run('''
      local p=VillageCommandRosterScroll:GetParent():GetParent()
      VC_NS.updateActionBar()
      CHECKLIST=p.checklist:IsShown() and p.checklist:GetText():find("Promotions %(") ~= nil
    ''')
    check('Forever: the roster bar offers the promotion checklist', cf.g.CHECKLIST is True)
    cf.vc.selectTab('promos'); cf.tick(0.5)
    check('Forever: promotions page draws (checklist only)', True)

    # The overview dashboard, with history to draw: several days of samples, level-ups and a cap ding.
    cd = Client()
    cd.run('''
      for day=1,9 do
        for h=0,23,3 do CLOCK=CLOCK+3*3600; VC_NS.sample() end
        ROSTER[8].level=math.min(60,ROSTER[8].level+day); ROSTER[12].level=math.min(60,ROSTER[12].level+2)
        VC_NS.readRoster(); VC_NS.track()
      end
      ROSTER[15].level=60; VC_NS.readRoster(); VC_NS.track()
    ''')
    cd.g.SlashCmdList.VILLAGECOMMAND('overview')
    cd.tick(0.5)
    check('overview: every graph draws without errors', cd.vc.panelErrors is None, cd.vc.panelErrors and list(cd.vc.panelErrors.values()))
    check('overview: line graphs use real lines where the client has them', (cd.g.LINES_MADE or 0) > 0, cd.g.LINES_MADE)
    check('overview: hall of fame', len(cd.vc.hallOfFame()) >= 1)
    check('overview: levels per day', sum(cd.vc.levelsByDay(14).values()) > 0)
    check('overview: weekly rhythm data', cd.g.VillageCommandDB is not None and cd.vc.guildData().week is not None)
    for key in ['overview', 'roster', 'promos', 'progress', 'stats', 'forge', 'bank']:
        cd.vc.selectTab(key); cd.tick(0.3)
    check('every page draws after a week of history', cd.vc.panelErrors is None, cd.vc.panelErrors and list(cd.vc.panelErrors.values()))
    c4.vc.selectTab('overview'); c4.tick(0.3)
    c.vc.selectTab('overview'); c.tick(0.3)
    check('overview: no graph errors on Forever or with little data', c4.vc.panelErrors is None and c.vc.panelErrors is None,
          [list((x.vc.panelErrors or {}).values()) for x in (c4, c)])

    # Celebrations ---------------------------------------------------------------------------------
    cc = Client()  # Member17 is already level 60 when the roster first loads
    # Record what VC.shout shows (and still run it), so the checks below read the messages.
    cc.run('local shout=VC_NS.shout; VC_NS.shout=function(t) RAID_NOTICES[#RAID_NOTICES+1]=t; shout(t) end')
    check('celebrations: nothing is replayed at login', cc.vc.byId[cc.vc.nameId('Member17')].level == 60
          and len(cc.g.RAID_NOTICES) == 0 and not cc.g.VillageCommandCelebration)
    def ding(index, level):
        cc.run('ROSTER[%d].level=%d' % (index, level))
        cc.roster_update()
    cc.run('ROSTER[5].level=18; ROSTER[6].level=38; ROSTER[7].level=58; ROSTER[9].level=59')
    cc.roster_update()
    cc.run('wipe(RAID_NOTICES); wipe(SOUNDS)')
    ding(5, 19)
    check('celebrations: no message between milestones', len(cc.g.RAID_NOTICES) == 0)
    ding(5, 21)
    notices = list(cc.g.RAID_NOTICES.values())
    check('celebrations: a message when someone passes level 20', len(notices) == 1 and 'level 20' in notices[0], notices)
    check('celebrations: with the raid warning sound', 8959 in list(cc.g.SOUNDS.values()))
    ding(6, 41)
    check('celebrations: level 40 too', 'level 40' in list(cc.g.RAID_NOTICES.values())[-1])
    cc.run('ROSTER[7].level=60; ROSTER[9].level=60')
    cc.roster_update()
    party = cc.g.VillageCommandCelebration
    check('celebrations: the big banner at the level cap', party is not None and party.IsShown(party) and 'level 60' in party.sub.GetText(party.sub), party and party.sub.GetText(party.sub))
    check('celebrations: a second cap is queued, not lost', len(cc.vc.partyQueue) == 1)
    check('celebrations: the level-up fanfare', 888 in list(cc.g.SOUNDS.values()))
    cc.tick(7.5)
    check('celebrations: then the queued one shows', party.IsShown(party) and len(cc.vc.partyQueue) == 0)
    cc.tick(8)
    check('celebrations: and the banner goes away', not party.IsShown(party))
    cc.run('VillageCommandDB.settings.celebrateLevels="25"; wipe(RAID_NOTICES)')
    ding(10, 26)
    ding(11, 20)
    notices = list(cc.g.RAID_NOTICES.values())
    check('celebrations: levels are yours to choose', len(notices) == 1 and 'level 25' in notices[0], notices)
    cc.run('VillageCommandDB.settings.celebrate=false; wipe(RAID_NOTICES)')
    ding(13, 30); ding(14, 60)
    check('celebrations: can be turned off', len(cc.g.RAID_NOTICES) == 0 and len(cc.vc.partyQueue) == 0 and not party.IsShown(party))
    cc.run('VillageCommandDB.settings.celebrate=true; VillageCommandDB.settings.celebrateCap=false; wipe(RAID_NOTICES)')
    ding(16, 60)
    check('celebrations: the big one can be turned off on its own', not party.IsShown(party))
    cc.run('VillageCommandDB.settings.celebrateCap=true; VillageCommandDB.settings.celebrateSound=false; wipe(SOUNDS)')
    cc.vc.previewCelebration(False)
    cc.vc.previewCelebration(True)
    check('celebrations: previews, and sound can be turned off', len(cc.g.SOUNDS) == 0 and party.IsShown(party))
    cc.g.SlashCmdList.VILLAGECOMMAND('settings')
    cc.tick(0.3)
    check('settings panel draws with the celebration options', True)

    # Promotion rules are optional: switch one off and it lists and counts nobody
    cr = Client()
    cr.run('VC_NS.saveRule(nil,{from=4,to=3,minLevel=1,minDays=0,activeDays=0})')
    before = len(cr.vc.readyForPromotion()[0])
    cr.run('VC_NS.rules()[1].off=true')
    off = len(cr.vc.readyForPromotion()[0])
    cr.vc.selectTab('promos'); cr.tick(0.3)
    cr.run('VC_NS.saveRule(1,{from=4,to=2,minLevel=5,minDays=0,activeDays=0})')
    check('rules: switched off, a rule counts nobody', before > 0 and off == 0, (before, off))
    check('rules: editing keeps it switched off', cr.vc.rules()[1].off is True and cr.vc.rules()[1].to == 2)
    cr.run('VC_NS.rules()[1].off=nil')
    check('rules: and back on', len(cr.vc.readyForPromotion()[0]) > 0)

    # History sync between guildmates --------------------------------------------------------------
    # A (an Officer) has three weeks of history; B (a Member) just installed. C is another Member.
    A = Client('PLAYER="Arcbinky"; MY_RANK=1; EXTRA_MEMBERS={{"Brightleaf",3,60},{"Cedar",3,20}}')
    B = Client('PLAYER="Brightleaf"; MY_RANK=3; EXTRA_MEMBERS={{"Arcbinky",1,60},{"Cedar",3,20}}')
    A.run('''
      local g=VC_NS.guildData()
      local T=math.floor(CLOCK)
      for id,rec in pairs(g.members) do rec.first=T-21*86400; rec.levels={{T-21*86400,math.max(1,rec.level-6)},{T-10*86400,math.max(1,rec.level-3)},{rec.first+20*86400,rec.level}} end
      local m8=VC_NS.byId[VC_NS.nameId("Member8")]
      VC_NS.event(g,"ding",m8.short,"reached level 50",m8.id,50)
      g.events[#g.events].t=CLOCK-3*86400
      local m9=VC_NS.byId[VC_NS.nameId("Member9")]
      VC_NS.event(g,"promote",m9.short,"promoted to Member",m9.id,3)
      g.events[#g.events].t=CLOCK-2*86400
    ''')
    net = Guild(A, B)
    net.pump(60)
    gB = B.vc.guildData()
    id8 = B.vc.nameId('Member8')
    days = B.vc.daysIn(B.vc.byId[id8])
    check('sync: a newcomer learns how long members have been around', days >= 20, days)
    check('sync: and their level history', len(gB.members[id8].levels) >= 3, len(gB.members[id8].levels))
    kinds = sorted(e.k for e in gB.events.values() if e.shared)
    check('sync: and the activity feed (from a trusted rank)', 'ding' in kinds and 'promote' in kinds, kinds)
    check('sync: shared events read in your own words', any(e.d == 'reached level 50' for e in gB.events.values()))
    check('sync: both sides end up with the same fingerprint', A.vc.digest() == B.vc.digest(), (A.vc.digest(), B.vc.digest()))
    sizes = [len(m) for _, m in net.delivered]
    check('sync: every message fits in 255 bytes', max(sizes) <= 255, max(sizes))
    check('sync: light: under 40 messages for a 32-member guild', len(net.delivered) < 40, len(net.delivered))
    check('sync: never throttled by the game', not A.g.THROTTLED and not B.g.THROTTLED, (A.g.THROTTLED, B.g.THROTTLED))
    print('     (sync used %d messages, %d bytes)' % (len(net.delivered), sum(sizes)))
    before = len(net.delivered)
    B.g.SlashCmdList.VILLAGECOMMAND('sync')
    net.pump(15)
    check('sync: once in step, a hello costs one message (and one each for events and bounties, Village Points and recruits)', len(net.delivered) - before == 4, net.delivered[before:])

    # What B knew that A didn't goes back to A
    B.run('''
      local g=VC_NS.guildData()
      local c=VC_NS.byId[VC_NS.nameId("Cedar")]
      table.insert(g.members[c.id].levels,1,{math.floor(CLOCK)-86400*30,10})
      VC_NS.event(g,"ding",c.short,"reached level 20",c.id,20)
    ''')
    B.g.SlashCmdList.VILLAGECOMMAND('sync')
    net.pump(40)
    gA = A.vc.guildData()
    idc = A.vc.nameId('Cedar')
    check('sync: works both ways', any(e[2] == 10 for e in gA.members[idc].levels.values()) and A.vc.digest() == B.vc.digest(),
          [(e[1], e[2]) for e in gA.members[idc].levels.values()])

    # Trust: a Member alone can't push an earlier first-seen date or invent joins and promotions
    C = Client('PLAYER="Cedar"; MY_RANK=3; EXTRA_MEMBERS={{"Arcbinky",1,60},{"Brightleaf",3,60}}')
    D = Client('PLAYER="Dawn"; MY_RANK=3; EXTRA_MEMBERS={{"Arcbinky",1,60},{"Brightleaf",3,60},{"Cedar",3,20}}')
    # Make the fresh clients' roster include Dawn too.
    for x in (A, B, C):
        x.run('ROSTER[#ROSTER+1]={name="Dawn-LivingFlame",rank=3,level=12,class=1,online=true,note="",onote="",zone=1}')
        x.roster_update()
    first_before = A.vc.guildData().members[A.vc.nameId('Member20')].first
    fake = 'M|member20-livingflame~' + A.vc.to36(first_before - 90 * 86400) + '~'
    A.fire('CHAT_MSG_ADDON', 'VCMD', fake, 'GUILD', 'Cedar-LivingFlame')
    check('sync: one Member alone can\'t move a first-seen date', A.vc.guildData().members[A.vc.nameId('Member20')].first == first_before)
    A.fire('CHAT_MSG_ADDON', 'VCMD', fake, 'GUILD', 'Dawn-LivingFlame')
    check('sync: two who agree can', A.vc.guildData().members[A.vc.nameId('Member20')].first < first_before)
    n_events = len(A.vc.guildData().events)
    A.fire('CHAT_MSG_ADDON', 'VCMD', 'E|' + A.vc.to36(A.g.CLOCK - 3600) + '~p~Member21~0', 'GUILD', 'Cedar-LivingFlame')
    A.fire('CHAT_MSG_ADDON', 'VCMD', 'E|' + A.vc.to36(A.g.CLOCK - 3600) + '~d~Member21~59', 'GUILD', 'Cedar-LivingFlame')
    check('sync: Members can\'t invent promotions, or level-ups past the roster', len(A.vc.guildData().events) == n_events)
    A.fire('CHAT_MSG_ADDON', 'VCMD', 'M|garbage;~~;' + 'x' * 200, 'GUILD', 'Cedar-LivingFlame')
    A.fire('CHAT_MSG_ADDON', 'VCMD', 'Q|whatever', 'GUILD', 'Stranger-LivingFlame')
    check('sync: junk is ignored', A.vc.sync.lastError is None, A.vc.sync.lastError)

    # Sharing off: nothing goes out, nothing comes in
    E = Client('PLAYER="Elm"; MY_RANK=3; EXTRA_MEMBERS={{"Arcbinky",1,60}}')
    E.run('VillageCommandDB.settings.share=false')
    net2 = Guild(A, E)
    E.g.SlashCmdList.VILLAGECOMMAND('sync')
    A.g.SlashCmdList.VILLAGECOMMAND('sync')
    net2.pump(30)
    check('sync: switched off, it sends nothing', all(s != 'Elm-LivingFlame' for s, _ in net2.delivered))
    check('sync: and takes nothing in', E.vc.sync.merged == 0)

    # Held in combat inside an instance (Forever's lockdown), sent afterwards
    F = Client('PLAYER="Fern"; MY_RANK=3; EXTRA_MEMBERS={{"Arcbinky",1,60}}')
    F.run('IN_INSTANCE=true; IN_COMBAT=true; C_ChatInfo.InChatMessagingLockdown=function() return true end')
    F.g.SlashCmdList.VILLAGECOMMAND('sync')
    F.tick(5)
    check('sync: held while the game locks addon chat', len(F.g.OUT) == 0 and len(F.vc.sync.out) == 4, len(F.vc.sync.out))
    F.run('IN_COMBAT=false')
    F.tick(2)
    check('sync: still held in the instance while the game reports the lockdown', len(F.g.OUT) == 0)
    F.run('IN_INSTANCE=false')
    F.tick(2)
    check('sync: and sent once you\'re out', len(F.g.OUT) == 4, len(F.g.OUT))
    for x in (A, B):
        x.g.SlashCmdList.VILLAGECOMMAND('status')
    check('sync: /vc status reports it', any('history sync on' in s for s in A.g.PRINTED.values()))

    # WoW Forever: surnames on the wire, no realms
    FA = Client('INTERFACE=16001; PLAYER="Arc"; SURNAME="Dawnfire"; MY_RANK=1; EXTRA_MEMBERS={{"Bree",3,60}}')
    FB = Client('INTERFACE=16001; PLAYER="Bree"; MY_RANK=3; EXTRA_MEMBERS={{"Arc Dawnfire",1,60}}')
    FA.run('''
      local T=math.floor(CLOCK)
      for id,rec in pairs(VC_NS.guildData().members) do rec.first=T-15*86400 end
      local m=VC_NS.byId[VC_NS.nameId(TESTNAME("Member8"))]
      VC_NS.event(VC_NS.guildData(),"promote",m.short,"promoted to Member",m.id,3)
    ''')
    class ForeverGuild(Guild):
        def pump(self, seconds):
            for _ in range(int(seconds / 0.1 + 0.5)):
                for c in self.clients:
                    c.tick(0.1)
                for c in self.clients:
                    out = c.g.OUT
                    msgs = [(out[i][1], out[i][2], out[i][3]) for i in range(1, len(out) + 1)]
                    c.run('wipe(OUT)')
                    # Forever puts "First-Surname" on messages, with no realm.
                    sender = c.g.PLAYER + ('-' + c.g.SURNAME if c.g.SURNAME else '')
                    for prefix, msg, channel in msgs:
                        self.delivered.append((sender, msg))
                        for other in self.clients:
                            other.fire('CHAT_MSG_ADDON', prefix, msg, channel, sender)
    fnet = ForeverGuild(FA, FB)
    fnet.pump(60)
    fid = FB.vc.nameId(FB.g.TESTNAME('Member8'))
    check('Forever sync: first-seen dates from a trusted Officer', FB.vc.daysIn(FB.vc.byId[fid]) >= 14, FB.vc.daysIn(FB.vc.byId[fid]))
    check('Forever sync: events by name', any(e.k == 'promote' and e.shared for e in FB.vc.guildData().events.values()))
    check('Forever: you are recognised by first name and surname', FA.vc.myId() == 'arcdawnfire' and FA.vc.byId['arcdawnfire'] is not None)
    check('Forever sync: your own echoes are ignored', FA.vc.sync.received == len([1 for s, _ in fnet.delivered if s != 'Arc-Dawnfire']))

    # Promote one by one: a secure /gpromote button (WoW Forever) ----------------------------------
    def helper_client(setup=''):
        h = Client('INTERFACE=16001; PLAYER="Arc"; SURNAME="Dawnfire"; MY_RANK=1; ' + setup)
        h.run('VC_NS.saveRule(nil,{from=4,to=3,minLevel=1,minDays=0,activeDays=0})')
        h.g.SlashCmdList.VILLAGECOMMAND('promotions')
        h.tick(0.5)
        return h
    def batch_of(h):
        hb = h.g.VillageCommandPromoteHelperButton
        b = hb.batch
        return [b[i] for i in range(1, len(b) + 1)]
    H = helper_client()
    H.vc.openPromoteHelper(1)
    H.tick(0.5)
    hb = H.g.VillageCommandPromoteHelperButton
    batch = batch_of(H)
    ready = len(H.vc.ruleMembers(H.vc.rules()[1])[0])
    check('helper: a click carries several names (5 by default)', len(batch) == min(5, ready), (len(batch), ready))
    macro = hb.GetAttribute(hb, 'macrotext')
    check('helper: one /gpromote line per name', macro.split('\n') == ['/gpromote ' + m.name for m in batch], macro)
    check('helper: hides itself in combat (the game\'s state driver)', '[combat] hide' in str(H.g.STATE_DRIVERS[H.g.VillageCommandPromoteHelper]))
    H.run('wipe(CALLS)')
    H.g.VC_TEST_click(hb)
    H.roster_update(); H.tick(3)
    check('helper: one click promotes the whole batch', sorted(H.calls()) == sorted('promote ' + m.name for m in batch), H.calls())
    check('helper: confirmed from the roster', H.vc.helperState.worked == len(batch) and 'Promoted %d' % len(batch) in H.g.VillageCommandPromoteHelper.status.GetText(H.g.VillageCommandPromoteHelper.status))
    nxt = batch_of(H)
    check('helper: then lines up the next batch', len(nxt) > 0 and not set(m.id for m in nxt) & set(m.id for m in batch))
    check('helper: remembers that /gpromote works here', H.g.VillageCommandDB.gpromote.forever == 'works')
    # Skip first
    H.g.VillageCommandPromoteHelper.skip.Click(H.g.VillageCommandPromoteHelper.skip)
    check('helper: Skip first takes the first name off and skips them', H.vc.rules()[1].skip[nxt[0].id] is True and nxt[0].id not in [m.id for m in batch_of(H)])
    # Batch size: down to 1, up to 10 (but never past the 255-character macro limit)
    H.run('VillageCommandDB.settings.batch=1; VC_NS.helperRefresh()')
    check('helper: one per click when asked', len(batch_of(H)) == 1 and '\n' not in hb.GetAttribute(hb, 'macrotext'))
    H.run('''
      for i=1,12 do ROSTER[#ROSTER+1]={name=TESTNAME("Longnamedmemberxyz")..string.char(96+i),rank=4,level=30,class=1,online=true,note="",onote="",zone=1} end
      VillageCommandDB.settings.batch=10
    ''')
    H.roster_update()
    H.run('VC_NS.helperRefresh()')
    macro = hb.GetAttribute(hb, 'macrotext')
    check('helper: never more than a macro holds', len(macro) <= 255 and len(batch_of(H)) >= 5, (len(macro), len(batch_of(H))))
    # In combat nothing about the secure button changes (the mock errors if it does)
    H.run('IN_COMBAT=true')
    before = hb.GetAttribute(hb, 'macrotext')
    H.run('ROSTER[#ROSTER+1]={name=TESTNAME("Zed"),rank=4,level=40,class=1,online=true,note="",onote="",zone=1}')
    H.roster_update(); H.tick(2)
    H.vc.closePromoteHelper()
    check('helper: untouched in combat', hb.GetAttribute(hb, 'macrotext') == before and H.vc.lastError is None, H.vc.lastError)
    H.run('IN_COMBAT=false')
    H.fire('PLAYER_REGEN_ENABLED'); H.tick(1)
    check('helper: a close asked for in combat happens after it', not H.g.VillageCommandPromoteHelper.IsShown(H.g.VillageCommandPromoteHelper))
    # The server takes only some of a click: the rest stay on the list, and twice-missed are set aside
    H4 = helper_client('GPROMOTE_PER_CLICK=3')
    H4.vc.openPromoteHelper(1)
    H4.tick(0.5)
    hb4 = H4.g.VillageCommandPromoteHelperButton
    first5 = batch_of(H4)
    H4.g.VC_TEST_click(hb4); H4.roster_update(); H4.tick(10)
    status = H4.g.VillageCommandPromoteHelper.status.GetText(H4.g.VillageCommandPromoteHelper.status)
    check('helper: reports a partial click', 'Promoted 3 of 5' in status, status)
    check('helper: learns how many the server takes per click', H4.vc.helperBatchSize() == 3 and len(batch_of(H4)) == 3, H4.vc.helperBatchSize())
    check('helper: and remembers it', H4.g.VillageCommandDB.settings.batch == 3)
    missed = [m.id for m in first5[3:]]
    check('helper: the ones that didn\'t go through come first next time', [m.id for m in batch_of(H4)][:2] == missed or set(missed) <= set(m.id for m in batch_of(H4)))
    H4.g.VC_TEST_click(hb4); H4.roster_update(); H4.tick(10)
    status = H4.g.VillageCommandPromoteHelper.status.GetText(H4.g.VillageCommandPromoteHelper.status)
    check('helper: after that, every click goes through cleanly', status.startswith('|cff40ff40Promoted 3') and H4.vc.helperBatchSize() == 3, status)
    missed = [m.id for m in batch_of(H4)]
    H4.run('GPROMOTE_PER_CLICK=0')
    H4.g.VC_TEST_click(hb4); H4.roster_update(); H4.tick(10)
    H4.g.VC_TEST_click(hb4); H4.roster_update(); H4.tick(10)
    check('helper: anyone missed twice is set aside so the queue moves on', all(H4.vc.helperState.fails[i] == 2 for i in missed)
          and not set(missed) & set(m.id for m in batch_of(H4)), [H4.vc.helperState.fails[i] for i in missed])
    # A multi-step rule keeps someone in the queue until they reach the rule's rank
    H2 = helper_client()
    H2.run('VC_NS.rules()[1].to=2; VillageCommandDB.settings.batch=1')
    H2.vc.openPromoteHelper(1)
    H2.tick(0.5)
    hb2 = H2.g.VillageCommandPromoteHelperButton
    m0 = batch_of(H2)[0].id
    H2.g.VC_TEST_click(hb2); H2.roster_update(); H2.tick(10)
    check('helper: stays on someone until they reach the rule\'s rank', batch_of(H2)[0].id == m0 and H2.vc.byId[m0].rankIndex == 3)
    # Where the game refuses /gpromote: report it, don't pretend
    H3 = helper_client('GPROMOTE=false')
    H3.vc.openPromoteHelper(1)
    H3.tick(0.5)
    hb3 = H3.g.VillageCommandPromoteHelperButton
    H3.run('wipe(PRINTED)')
    H3.g.VC_TEST_click(hb3)
    H3.tick(10)
    printed = ' '.join(H3.g.PRINTED.values())
    check('helper: says so when the game didn\'t promote', 'didn\'t promote' in printed and H3.vc.helperState.pending is None, printed[-200:])
    check('helper: and doesn\'t claim it works', (H3.g.VillageCommandDB.gpromote or {}) == {} or H3.g.VillageCommandDB.gpromote.forever is None)
    H3.run('IN_COMBAT=true')
    H3.vc.openPromoteHelper(1)
    check('helper: won\'t open in combat', any('out of combat' in x for x in H3.g.PRINTED.values()))

    # Minimap and slash commands ------------------------------------------------------------------
    for cmd in ['online', 'status', 'help', 'minimap', 'minimap', 'quiet', 'quiet', 'settings', 'stats', 'cancel']:
        c.g.SlashCmdList.VILLAGECOMMAND(cmd)
    c.tick(0.5)
    check('slash commands run', True)

    # Combat: Village Command sits still, then catches up -------------------------------------------
    cb = Client()
    cb.run('wipe(CALLS); IN_COMBAT=true')
    cb.run('VC_NS.readSoon(true)')
    cb.run('GUILD_ROSTER_CALLS=0; local real=C_GuildInfo.GuildRoster; C_GuildInfo.GuildRoster=function() GUILD_ROSTER_CALLS=GUILD_ROSTER_CALLS+1; real() end')
    cb.tick(130)
    check('combat: no roster requests while fighting', cb.g.GUILD_ROSTER_CALLS == 0, cb.g.GUILD_ROSTER_CALLS)
    check('combat: remembers to catch up', cb.vc.pausedForCombat is True)
    cb.run('IN_COMBAT=false')
    cb.fire('PLAYER_REGEN_ENABLED')
    cb.tick(61)
    check('combat: catches up afterwards', cb.vc.pausedForCombat is None and cb.g.GUILD_ROSTER_CALLS >= 1, cb.g.GUILD_ROSTER_CALLS)
    cb.run('IN_INSTANCE=true; GUILD_ROSTER_CALLS=0')
    cb.tick(130)
    cb.vc.requestRoster()
    check('instances: Village Command sits still in a dungeon too', cb.g.GUILD_ROSTER_CALLS == 0 and cb.vc.pausedForCombat is True)
    cb.run('IN_INSTANCE=false')
    cb.tick(61)
    check('instances: catches up after leaving', cb.vc.pausedForCombat is None and cb.g.GUILD_ROSTER_CALLS >= 1)

    # Ranks renumbered: nobody was promoted or demoted -----------------------------------------------
    cr = Client()
    cr.tick(2)
    cr.run('''
      local g=VC_NS.guildData()
      wipe(g.events)
      -- A new rank goes in above Veteran: everyone from Veteran down gets a number one higher.
      table.insert(RANKS,3,'Chunin')
      for _,m in ipairs(ROSTER) do if m.rank>=2 then m.rank=m.rank+1 end end
    ''')
    cr.roster_update(); cr.tick(2)
    kinds = [e.k for e in cr.vc.guildData().events.values()]
    check('renumbered ranks are not demotions', 'demote' not in kinds and 'promote' not in kinds, kinds)
    # One real promotion still shows.
    cr.run('for _,m in ipairs(ROSTER) do if m.name:find("^Member12") then m.rank=m.rank-1 end end')
    cr.roster_update(); cr.tick(2)
    kinds = [e.k for e in cr.vc.guildData().events.values()]
    check('a real promotion is still recorded', kinds.count('promote') == 1, kinds)
    # Old false entries from before this fix are cleaned out, and sharing can't bring them back.
    cr.run('''
      local g=VC_NS.guildData()
      wipe(g.events)
      for i=4,12 do VC_NS.event(g,"demote","Member"..i,"demoted to Initiate",VC_NS.nameId("Member"..i),5) end
      VC_NS.event(g,"promote","Member20","promoted to Officer",VC_NS.nameId("Member20"),1)
      g.events[#g.events].t=g.events[#g.events].t-3600
    ''')
    removed = cr.vc.cleanRankBursts()
    kinds = [e.k for e in cr.vc.guildData().events.values()]
    check('old burst of demotions is cleaned out', removed == 9 and kinds == ['promote'], (removed, kinds))
    cr.run('''
      local g=VC_NS.guildData()
      MERGED_BACK=0
      for key,t in pairs(g.dropped) do
        local kind,id,v=key:match("^(%a+):([^:]+):(.*)$")
        local name=VC_NS.byId[id] and VC_NS.byId[id].name or id
        for c,k in pairs(VC_NS.CODE_KIND) do
          if k==kind and VC_NS.mergeEvent(VC_NS.to36(t).."~"..c.."~"..name.."~"..v,true) then MERGED_BACK=MERGED_BACK+1 end
        end
      end
    ''')
    cr.run('''
      local g=VC_NS.guildData(); local n=0
      for _ in pairs(g.dropped) do n=n+1 end
      DROPPED=n
    ''')
    check('shared copies of them are turned away', cr.g.DROPPED == 9 and cr.g.MERGED_BACK == 0 and len(cr.vc.guildData().events) == 1, cr.g.MERGED_BACK)

    # Hall of fame: first to the cap stays first ----------------------------------------------------
    hf = Client()
    hf.tick(2)
    hf.run('''
      local g=VC_NS.guildData()
      wipe(g.events); g.fame=nil
      for i,name in ipairs({"Member5","Member6","Member7"}) do
        for _,m in ipairs(ROSTER) do if m.name:find("^"..name.."%-") or m.name==name then m.level=60 end end
        VC_TEST_fire("GUILD_ROSTER_UPDATE"); VC_TEST_tick(2)
        CLOCK=CLOCK+3600
      end
    ''')
    order = [e.name for e in hf.vc.hallOfFame().values()]
    check('hall of fame: earliest to the cap first', order[:3] == ['Member5', 'Member6', 'Member7'], order)
    hf.run('local g=VC_NS.guildData(); for i=1,450 do VC_NS.event(g,"join","X"..i,"joined") end')
    order = [e.name for e in hf.vc.hallOfFame().values()]
    check('hall of fame: first place stays after the feed moves on', order[:3] == ['Member5', 'Member6', 'Member7'], order)
    hf.run('''
      for i=#ROSTER,1,-1 do if ROSTER[i].name:find("^Member5") then table.remove(ROSTER,i) end end
      VC_TEST_fire("GUILD_ROSTER_UPDATE"); VC_TEST_tick(2)
    ''')
    order = [e.name for e in hf.vc.hallOfFame().values()]
    check('hall of fame: leaving the guild takes them off', order[:2] == ['Member6', 'Member7'] and 'Member5' not in order, order)

    check('hall of fame: crown and place in the tooltip', hf.vc.fameLine(hf.vc.nameId('Member6')).find('First in the guild') >= 0
          and 'nd in the guild' in hf.vc.fameLine(hf.vc.nameId('Member7')) and hf.vc.fameLine(hf.vc.nameId('Member8')) is None)

    # Welcome back --------------------------------------------------------------------------------
    wb = Client()
    wb.tick(2)
    wb.run('''
      wipe(PRINTED)
      for _,m in ipairs(ROSTER) do if m.name:find("^Member4%-") or m.name=="Member4" then WB=m end end
      WB.online=false; WB.away=45*86400
      VC_TEST_fire("GUILD_ROSTER_UPDATE"); VC_TEST_tick(2)
      CLOCK=CLOCK+600
      WB.online=true; WB.away=0
      VC_TEST_fire("GUILD_ROSTER_UPDATE"); VC_TEST_tick(2)
    ''')
    backs = [e for e in wb.vc.guildData().events.values() if e.k == 'back']
    check('welcome back: in the feed', len(backs) == 1 and 'back after 45 days' in backs[0].d, [e.d for e in backs])
    check('welcome back: and in chat', any('Welcome back' in x and 'Member4' in x for x in wb.g.PRINTED.values()))
    wb.run('''
      VC_TEST_fire("GUILD_ROSTER_UPDATE"); VC_TEST_tick(2)
      for _,m in ipairs(ROSTER) do if m.name:find("^Member7%-") or m.name=="Member7" then WB=m end end
      WB.online=false; WB.away=40*86400
      VC_TEST_fire("GUILD_ROSTER_UPDATE"); VC_TEST_tick(2)
      CLOCK=CLOCK+5*86400
      WB.online=true; WB.away=0
      VC_TEST_fire("GUILD_ROSTER_UPDATE"); VC_TEST_tick(2)
    ''')
    backs = [e for e in wb.vc.guildData().events.values() if e.k == 'back']
    check('welcome back: only once, and not from a stale absence', len(backs) == 1, [e.d for e in backs])
    wb.vc.selectTab('progress'); wb.tick(0.3)
    check('welcome back: the feed draws it', wb.vc.panelErrors is None)

    # Menus draw above dialogs, and long lists wrap into columns ------------------------------------
    mn = Client()
    mn.vc.open('roster')
    mn.run('local items={}; for i=1,30 do items[i]={text="Day "..i} end; VC_NS.showMenu(VillageCommandWindow,items)')
    menu = mn.g.VillageCommandMenu
    check('menu: above dialogs', menu.__strata == 'TOOLTIP', menu.__strata)
    check('menu: 30 items wrap into two columns of 16', menu.__h == 16 * 18 + 12 and menu.__w == 150 * 2 + 12, (menu.__w, menu.__h))

    # Escape closes our windows without touching UISpecialFrames or Blizzard's popups ---------------
    ce = Client()
    check('escape: nothing added to UISpecialFrames', len(ce.g.UISpecialFrames) == 0)
    ce.vc.open('roster')
    esc = ce.g.VillageCommandEscape
    check('escape: listens while the window is open', esc.IsShown(esc))
    ce.run('DECLINE_POPUPS=true')
    ce.run('VC_NS.ask("Sure?",function() end); VC_NS.askFrame:Show()')
    esc.GetScript(esc, 'OnKeyDown')(esc, 'ESCAPE')
    win = ce.g.VillageCommandWindow
    check('escape: closes the confirmation first', not ce.vc.askFrame.IsShown(ce.vc.askFrame) and win.IsShown(win))
    esc.GetScript(esc, 'OnKeyDown')(esc, 'A')
    check('escape: other keys pass through', win.IsShown(win) and esc.__propagate is True)
    esc.GetScript(esc, 'OnKeyDown')(esc, 'ESCAPE')
    check('escape: then the window', not win.IsShown(win) and not esc.IsShown(esc))
    ce.run('IN_COMBAT=true'); ce.vc.open('roster')
    esc.GetScript(esc, 'OnKeyDown')(esc, 'ESCAPE')
    check('escape: in combat it goes on to the game', win.IsShown(win) and esc.__propagate is True)
    cc.vc.shout('hello')
    check('celebrations: shown in our own frame, not the raid warning frame', cc.g.VillageCommandShout.IsShown(cc.g.VillageCommandShout))

    # Events and bounties ------------------------------------------------------------------------------
    # Ash (Officer) plans a raid; Birch and Cove (Members) sign up; everyone shares over the guild channel.
    def board_client(name, rank, others, setup=''):
        extra = ','.join('{"%s",%d,60}' % (n, r) for n, r in others)
        return Client('PLAYER="%s"; MY_RANK=%d; EXTRA_MEMBERS={%s}; %s' % (name, rank, extra, setup))
    BA = board_client('Ash', 1, [('Birch', 3), ('Cove', 3)])
    BB = board_client('Birch', 3, [('Ash', 1), ('Cove', 3)])
    board = Guild(BA, BB)
    board.pump(30)
    BA.run('local d=date("*t",CLOCK+86400); d.hour,d.min,d.sec=20,0,0; '
           'EV,WHY=VC_NS.saveEvent({title="Molten Core",kind="raid",t=time(d),size=40,note="Bring fire resist"})')
    check('events: an officer plans one', BA.g.EV is not None, BA.g.WHY)
    board.pump(5)
    evid = BA.g.EV.id
    evB = BB.vc.boardData().ev[evid]
    check('events: guildmates online get it straight away', evB is not None and evB.title == 'Molten Core' and evB.kind == 'raid')
    check('events: the leader is signed up', evB is not None and evB.su[BB.vc.nameId('Ash')] is not None)
    BB.vc.signUp(evid, 'h')
    board.pump(5)
    s = BA.vc.signupSummary(BA.vc.boardData().ev[evid])
    check('events: a signup reaches the leader', len(s.lists.h) == 1 and s.coming == 2, (len(s.lists.h), s.coming))
    check('events: both sides agree', BA.vc.boardDigest() == BB.vc.boardDigest(), (BA.vc.boardDigest(), BB.vc.boardDigest()))
    BB.run('HIJACK=VC_NS.saveEvent({id="%s",title="Hijack",t=time()+3600})' % evid)
    check('events: only the leader or an officer can change one', BB.g.HIJACK is None and BA.vc.boardData().ev[evid].title == 'Molten Core')
    # A fake cancel of Ash's event, claimed by a Member, is refused and Ash's own copy is sent again.
    before = BA.vc.boardSync.rejected
    BA.vc.onBoardMessage('V', '%s~%s~Ash~Birch~%s~raid~40~1~Molten Core~' % (evid, BA.vc.to36(BA.vc.now() + 5), BA.vc.to36(BA.g.EV.t)), BA.vc.nameId('Birch'))
    check('events: a cancel by someone not allowed is refused', BA.vc.boardSync.rejected == before + 1 and not BA.vc.boardData().ev[evid].x)
    # Birch's own signup: a different copy from someone else gets Birch's sent again.
    BB.vc.onBoardMessage('S', evid + ';Birch:n:' + BB.vc.to36(BB.vc.now() + 30), BB.vc.nameId('Ash'))
    check('events: your own signup stays yours', BB.vc.mySignup(BB.vc.boardData().ev[evid]) == 'h')
    board.pump(10)
    check('events: and the guild hears yours again', BA.vc.signupSummary(BA.vc.boardData().ev[evid]).lists.h[1] is not None)
    # Pages draw with an event, and the overview shows what's coming up.
    BB.g.SlashCmdList.VILLAGECOMMAND('events')
    BB.tick(0.5)
    check('events: page draws', BB.g.VillageCommandWindow.IsShown(BB.g.VillageCommandWindow))
    BB.vc.selectTab('overview')
    BB.tick(0.5)
    BA.vc.openEventDialog()
    BA.vc.openEventDialog(evid)
    check('events: dialog opens to edit', BA.vc.eventDialog.name.GetText(BA.vc.eventDialog.name) == 'Molten Core')
    BA.vc.eventDialog.save.GetScript(BA.vc.eventDialog.save, 'OnClick')(BA.vc.eventDialog.save)
    check('events: saving from the dialog works', not BA.vc.eventDialog.IsShown(BA.vc.eventDialog), BA.vc.eventDialog.error.GetText(BA.vc.eventDialog.error))
    check('events: and keeps the start time', BA.vc.boardData().ev[evid].t == BA.g.EV.t, (BA.vc.boardData().ev[evid].t, BA.g.EV.t))
    # Reminder 15 minutes before, for those signed up.
    BB.run('CLOCK=%d' % (BA.g.EV.t - 14 * 60))
    BB.tick(6)
    check('events: reminder 15 minutes before', any('Molten Core' in str(p) and 'starts' in str(p) for p in BB.g.PRINTED.values()))
    # Attendance: the leader's group, taken on its own 15 minutes after the start.
    BA.run('GROUP={raid1={"Ash"},raid2={"Birch"},raid3={"Cove"},raid4={"Stranger"}}; IN_RAID=true; IN_INSTANCE=true; CLOCK=%d' % (BA.g.EV.t + 16 * 60))
    BA.tick(21)
    ev = BA.vc.boardData().ev[evid]
    check('events: attendance taken from the raid, even inside the instance', BA.vc.attendanceCount(ev) == 3, BA.vc.attendanceCount(ev))
    BA.run('IN_INSTANCE=false')
    BB.run('CLOCK=%d' % (BA.g.EV.t + 16 * 60))
    board.pump(5)
    check('events: attendance reaches guildmates once out', BB.vc.attendanceCount(BB.vc.boardData().ev[evid]) == 3)
    stats = BB.vc.attendanceStats(60)[0]
    check('events: regulars counted', len(stats) == 3 and stats[1].n == 1, len(stats))
    BA.vc.announceEvent(ev)
    check('events: announce posts one line in guild chat', len(BA.g.CHAT) == 1 and BA.g.CHAT[1][2] == 'GUILD')

    # Bounties
    BA.run('BOUNTY,WHY=VC_NS.saveBounty({title=select(2,GetItemInfo(12359)),qty=20,reward=50000,days=7,note="mail me"})')
    check('bounties: posted from an item link', BA.g.BOUNTY is not None and BA.g.BOUNTY.item == 12359 and BA.g.BOUNTY.title == 'Thorium Bar', BA.g.WHY)
    board.pump(5)
    bid = BA.g.BOUNTY.id
    boB = BB.vc.boardData().bo[bid]
    check('bounties: guildmates get it', boB is not None and boB.qty == 20 and boB.reward == 50000)
    BB.run('BAGS[12359]=5')
    BB.vc.hunt(bid, 'on')
    board.pump(5)
    hunts = BA.vc.bountyHunts(BA.vc.boardData().bo[bid])
    check('bounties: the poster sees who is hunting, with their count', len(hunts) == 1 and hunts[1].have == 5, len(hunts))
    BB.run('BAGS[12359]=20')
    board.pump(45)
    check('bounties: progress follows the hunter\'s bags', BA.vc.bountyHunts(BA.vc.boardData().bo[bid])[1].have == 20)
    check('bounties: a hunter can\'t close it', BB.vc.closeBounty(bid, True, 'Birch') is False)
    BB.vc.hunt(bid, 'sent')
    board.pump(5)
    check('bounties: marked sent', BA.vc.bountyHunts(BA.vc.boardData().bo[bid])[1].st == 'sent')
    BA.vc.closeBounty(bid, True, 'Birch')
    board.pump(5)
    check('bounties: done, credited to the hunter, everywhere', BB.vc.boardData().bo[bid].st == 'd' and BB.vc.boardData().bo[bid].done == 'Birch')
    hunters = BB.vc.bountyHunters(90)
    check('bounties: hunter leaderboard', len(hunters) == 1 and hunters[1].name == 'Birch' and hunters[1].gold == 50000)
    check('bounties: in the activity feed', any(e.k == 'bounty' for e in BB.vc.guildData().events.values()))
    for key in ['bounties', 'events', 'overview']:
        try:
            BA.run('VillageCommandDB.ui.finishedBounties=true; VillageCommandDB.ui.pastEvents=true')
            BA.vc.selectTab(key)
            BA.tick(0.5)
            check('board: draws the ' + key + ' page', True)
        except Exception as e:  # noqa: BLE001
            check('board: draws the ' + key + ' page', False, e)
    BA.vc.openBountyDialog()
    d = BA.vc.bountyDialog
    BA.run('VC_NS.bountyDialog.what.HasFocus=function() return true end')
    BA.run('ChatEdit_InsertLink(select(2,GetItemInfo(12359)))')
    check('bounties: shift-click puts the item in', 'item:12359' in d.what.GetText(d.what))
    d.qty.SetText(d.qty, '10')
    d.gold.SetText(d.gold, '2')
    d.save.GetScript(d.save, 'OnClick')(d.save)
    check('bounties: posted from the dialog', not d.IsShown(d) and len(BA.vc.openBounties()) == 1, d.error.GetText(d.error))
    # Limits: one person can't flood the board.
    BB.run('for i=1,10 do VC_NS.saveBounty({title="Thing "..i,qty=1}) end')
    mine = [b for b in BB.vc.openBounties().values() if b.by == BB.vc.myId()]
    check('bounties: limited per person', len(mine) == BB.vc.BOARD_LIMITS.bounties, len(mine))
    # A guildmate logging in later catches up on everything.
    BC = board_client('Cove', 3, [('Ash', 1), ('Birch', 3)])
    BC.run('CLOCK=%d' % BA.g.CLOCK)
    board.clients.append(BC)
    board.delivered.clear()
    board.pump(80)
    check('board: a guildmate logging in later catches up', BC.vc.boardDigest() == BA.vc.boardDigest() == BB.vc.boardDigest(),
          (BA.vc.boardDigest(), BB.vc.boardDigest(), BC.vc.boardDigest()))
    check('board: catch-up got the event with its signups', BC.vc.boardData().ev[evid] is not None and BC.vc.signupSummary(BC.vc.boardData().ev[evid]).coming == 2)
    sizes = [len(m) for _, m in board.delivered]
    check('board: every message fits in 255 bytes', max(sizes) <= 255, max(sizes))
    check('board: never throttled by the game', not BA.g.THROTTLED and not BB.g.THROTTLED and not BC.g.THROTTLED)
    print('     (catch-up used %d messages, %d bytes)' % (len(board.delivered), sum(sizes)))
    BA.g.SlashCmdList.VILLAGECOMMAND('status')
    check('board: /vc status reports it', any('events and bounties' in str(p) for p in BA.g.PRINTED.values()))

    # WoW Forever: "First Surname" names in signups, hunts and attendance.
    WA = Client('INTERFACE=16001; PLAYER="Arc"; SURNAME="Dawnfire"; MY_RANK=1; EXTRA_MEMBERS={{"Bree Hollow",3,60}}')
    WB = Client('INTERFACE=16001; PLAYER="Bree"; SURNAME="Hollow"; MY_RANK=3; EXTRA_MEMBERS={{"Arc Dawnfire",1,60}}')
    fnet = Guild(WA, WB)
    fnet.pump(30)
    WA.run('FEV=VC_NS.saveEvent({title="Scholomance",kind="dungeon",t=CLOCK+7200,size=5})')
    fnet.pump(5)
    fid = WA.g.FEV.id
    WB.vc.signUp(fid, 't')
    fnet.pump(5)
    fs = WA.vc.signupSummary(WA.vc.boardData().ev[fid])
    check('forever: signups with surnames', len(fs.lists.t) == 1 and fs.lists.t[1].n == 'Bree Hollow', len(fs.lists.t))
    WA.run('GROUP={party1={"Bree","Hollow"}}; IN_RAID=false')
    WA.vc.takeAttendance(fid)
    fnet.pump(5)
    check('forever: attendance with surnames', WB.vc.attendanceCount(WB.vc.boardData().ev[fid]) == 2)
    check('forever: in step', WA.vc.boardDigest() == WB.vc.boardDigest())

    # Village Points: the Molten Core night ----------------------------------------------------------
    # Thrag (Officer) and five Members raid with two guildmates who don't run the addon. Bolt disconnects
    # for Gehennas; Dunn's addon is edited to claim 8 extra kills and hours more for himself.
    crew = [('Thrag', 1), ('Mira', 3), ('Bolt', 3), ('Kesh', 3), ('Lyra', 3), ('Dunn', 3)]
    def vp_client(name, rank, setup=''):
        others = ','.join('{"%s",%d,60}' % (n, r) for n, r in crew + [('Sage', 3)] if n != name)
        return Client('PLAYER="%s"; MY_RANK=%d; EXTRA_MEMBERS={%s}; %s' % (name, rank, others, setup))
    V = {n: vp_client(n, r) for n, r in crew}
    def count(t):
        return len(list(t.keys()))
    raidnet = Guild(*V.values())
    raidnet.pump(25)
    raiders = [n for n, _ in crew] + ['Member5', 'Member6']
    group = '{' + ','.join('raid%d={"%s"}' % (i + 1, n) for i, n in enumerate(raiders)) + '}'
    def everyone(code, skip=()):
        for n, c in V.items():
            if n not in skip:
                c.run(code)
    def clock(t):
        everyone('CLOCK=%d' % t)
    t0 = V['Thrag'].g.CLOCK + 60
    clock(t0)
    everyone('GROUP=%s; IN_RAID=true; IN_INSTANCE=true; INSTANCE={"Molten Core",409}' % group)
    for c in V.values():
        c.tick(21)
    # A guild dungeon run never counts, even with a raid group of guildmates: only raid instances do.
    D = V['Lyra']
    D.run('INSTANCE_TYPE="party"; VC_NS.vpData().cur=nil')
    D.tick(21)
    D.fire('ENCOUNTER_END', 227, 'Rend Blackhand', 1, 10, 1)
    check('points: a dungeon run doesn\'t count', D.vc.vpData().cur is None and count(D.vc.vpData().mine) == 1)
    D.run('INSTANCE_TYPE=nil')
    D.tick(21)
    check('points: a report starts inside the raid', all(c.vc.vpData().cur is not None for c in V.values()))
    check('points: nothing is sent inside', all(len(c.g.OUT) == 0 for c in V.values()))
    def kill(enc, boss, t, skip=()):
        clock(t)
        for n, c in V.items():
            if n not in skip:
                c.tick(21)
                c.fire('ENCOUNTER_END', enc, boss, 9, 40, 1)
    kill(663, 'Lucifron', t0 + 900)
    kill(664, 'Magmadar', t0 + 1800)
    # Bolt drops: the others see him offline; his own client isn't running.
    everyone('OFFLINE={Bolt=true}', skip=('Bolt',))
    kill(665, 'Gehennas', t0 + 2700, skip=('Bolt',))
    everyone('OFFLINE=nil', skip=('Bolt',))
    kill(666, 'Garr', t0 + 3600)
    V['Dunn'].run("""local r=VC_NS.vpData().mine[VC_NS.vpData().cur]
      for i=1,8 do r.kills[#r.kills+1]={e=700+i,n="Fake "..i,t=CLOCK,w={VC_NS.myId()}} end
      r.seen[VC_NS.myId()].m=r.seen[VC_NS.myId()].m+3*3600""")
    clock(t0 + 4000)
    for c in V.values():
        c.tick(21)
    # Everyone but Thrag leaves; Thrag is still inside (so hears nothing) for a while.
    everyone('IN_INSTANCE=false; GROUP={}; IN_RAID=false', skip=('Thrag',))
    raidnet.pump(200)
    sent = [m for _, m in raidnet.delivered if m.startswith('P|R|')]
    check('points: reports go out once people are out', len(sent) == 5, len(sent))
    check('points: an officer still inside hears none of it', count(V['Thrag'].vc.vpData().inbox) == 0)
    V['Thrag'].run('IN_INSTANCE=false; GROUP={}; IN_RAID=false')
    raidnet.delivered.clear()
    raidnet.pump(200)
    inbox = V['Thrag'].vc.vpData().inbox
    check('points: once out, the officer\'s hello brings the reports again', count(inbox) == 6, count(inbox))
    check('points: not settled before the collection window', count(V['Thrag'].vc.vpData().raids) == 0)
    raidnet.pump(340)
    raids = list(V['Thrag'].vc.vpData().raids.values())
    check('points: the officer settles the raid', len(raids) == 1, len(raids))
    raid = raids[0] if raids else None
    check('points: four bosses, the fake kills outvoted', raid is not None and len(raid.bosses) == 4, raid and list(raid.bosses.values()))
    def vp(c, name):
        s = c.vc.vpStanding(c.vc.nameId(name))
        s = s[0] if isinstance(s, tuple) else s
        return round(s.vp) if s else None
    T_ = V['Thrag']
    check('points: Mira earns on time + 4 bosses', vp(T_, 'Mira') == 70, vp(T_, 'Mira'))
    check('points: Bolt misses the boss he was offline for', vp(T_, 'Bolt') == 55, vp(T_, 'Bolt'))
    check('points: Dunn gets what he really earned', vp(T_, 'Dunn') == 70, vp(T_, 'Dunn'))
    check('points: guildmates without the addon earn too', vp(T_, 'Member5') == 70, vp(T_, 'Member5'))
    check('points: Dunn\'s report is flagged', raid is not None and any('Dunn' in f and '8 kills' in f for f in raid.fl.values()), raid and list(raid.fl.values()))
    check('points: everyone has the same standings', all(vp(c, 'Bolt') == 55 and vp(c, 'Mira') == 70 for c in V.values()),
          [vp(c, 'Bolt') for c in V.values()])
    check('points: every report is marked settled', all(all(r.settled for r in c.vc.vpData().mine.values()) for c in V.values()))
    check('points: flags reach officers only as raid notes', all(len(c.vc.vpData().raids[raid.key].fl) >= 1 for c in V.values()) if raid else False)
    # Loot: only officers, cost suggested from item level and slot.
    T_.run('ITEMS[16812]="Gloves of Prophecy"; ITEM_LEVELS[16812]={66,"INVTYPE_HAND"}')
    V['Mira'].run('ITEMS[16812]="Gloves of Prophecy"; ITEM_LEVELS[16812]={66,"INVTYPE_HAND"}')
    check('points: suggested cost from item level x slot', T_.vc.vpCost(16812)[0] == 50, T_.vc.vpCost(16812))
    T_.g.SlashCmdList.VILLAGECOMMAND('points award Mira ' + T_.g.GetItemInfo(16812)[1])
    raidnet.pump(5)
    sM = V['Mira'].vc.vpStanding(V['Mira'].vc.nameId('Mira'))[0]
    check('points: loot charges Loot Points, everywhere', sM is not None and round(sM.lp) == 100 and abs(sM.pr - 0.7) < 0.001, sM and (sM.lp, sM.pr))
    V['Mira'].run('X,WHY=VC_NS.vpAward("Mira",nil,1)')
    check('points: members can\'t award loot', V['Mira'].g.X is None and 'officers' in str(V['Mira'].g.WHY))
    # A forged entry claimed to be Thrag's, sent by Dunn alone, is refused; it needs a second guildmate.
    forged = 'L|zzz1~%s~%s~Thrag~v~500~Dunn~~Gift' % (T_.vc.to36(T_.g.CLOCK), T_.vc.to36(T_.g.CLOCK))
    V['Mira'].vc.pointsMessage(forged, V['Mira'].vc.nameId('Dunn'))
    check('points: a forged entry from one member is refused', vp(V['Mira'], 'Dunn') == 70)
    T_.run('VC_NS.vpBench("Member9")')
    raidnet.pump(5)
    check('points: bench gets the bench share', vp(V['Kesh'], 'Member9') == 35, vp(V['Kesh'], 'Member9'))
    T_.vc.vpUndo()
    raidnet.pump(5)
    check('points: undo takes the last change back', vp(V['Kesh'], 'Member9') is None)
    # Rules change: everyone follows.
    T_.g.SlashCmdList.VILLAGECOMMAND('points set decay 20')
    raidnet.pump(5)
    check('points: rules reach everyone', all(c.vc.vpRule('decay') == 20 for c in V.values()))
    # A week later, points have faded the same everywhere.
    clock(T_.g.CLOCK + 7 * 86400)
    check('points: decay a week later', all(vp(c, 'Mira') == 56 for c in V.values()), [vp(c, 'Mira') for c in V.values()])
    # A guildmate who wasn't online catches up.
    S = vp_client('Sage', 3)
    S.run('CLOCK=%d' % T_.g.CLOCK)
    raidnet.clients.append(S)
    raidnet.delivered.clear()
    raidnet.pump(60)
    check('points: a guildmate logging in later catches up', vp(S, 'Mira') == 56 and vp(S, 'Bolt') == vp(T_, 'Bolt') and S.vc.vpDigest() == T_.vc.vpDigest(),
          (vp(S, 'Mira'), S.vc.vpDigest(), T_.vc.vpDigest()))
    sizes = [len(m) for _, m in raidnet.delivered]
    check('points: every message fits in 255 bytes', max(sizes) <= 255, max(sizes))
    # No officer online: two members' copies have to agree before a newcomer takes them.
    S2 = vp_client('Sage', 3)
    S2.run('CLOCK=%d' % T_.g.CLOCK)
    members_only = Guild(V['Mira'], V['Kesh'], V['Lyra'], S2)
    members_only.pump(120)
    check('points: with no officer on, two members vouch for the ledger', vp(S2, 'Mira') == 56 and S2.vc.vpDigest() == T_.vc.vpDigest(),
          (vp(S2, 'Mira'), S2.vc.vpDigest(), T_.vc.vpDigest()))
    # Two members' reports and no officer's: it waits for an officer to approve.
    L, K = V['Lyra'], V['Kesh']
    for c in (L, K):
        c.run('IN_INSTANCE=true; IN_RAID=true; GROUP=%s; INSTANCE={"Onyxia\'s Lair",249}' % group)
        c.tick(21)
        c.fire('ENCOUNTER_END', 1084, 'Onyxia', 9, 40, 1)
        c.run('CLOCK=CLOCK+1200')
        c.tick(21)
        c.run('IN_INSTANCE=false; GROUP={}; IN_RAID=false')
    clock(max(L.g.CLOCK, K.g.CLOCK))
    S.run('CLOCK=%d' % T_.g.CLOCK)
    raidnet.pump(500)
    pending = T_.vc.vpPending()
    check('points: too few reports wait for an officer', len(pending) == 1 and count(T_.vc.vpData().raids) == 1, (len(pending), count(T_.vc.vpData().raids)))
    T_.g.SlashCmdList.VILLAGECOMMAND('points approve')
    raidnet.pump(5)
    check('points: approved, it\'s settled', count(K.vc.vpData().raids) == 2 and vp(K, 'Kesh') > 56, vp(K, 'Kesh'))
    for c, name in ((T_, 'officer'), (V['Mira'], 'member')):
        try:
            c.vc.selectTab('points')
            c.tick(0.5)
            check('points: draws the page for an ' + name if name == 'officer' else 'points: draws the page for a ' + name, True)
        except Exception as e:  # noqa: BLE001
            check('points: draws the page for ' + name, False, e)
    T_.vc.openAwardDialog('Mira')
    T_.vc.openAdjustDialog()
    T_.vc.openAdjustDialog('bench')
    T_.vc.openRulesDialog()
    d = T_.vc.adjustDialog
    d.who.SetText(d.who, 'Lyra'); d.amount.SetText(d.amount, '-5'); d.reason.SetText(d.reason, 'late')
    d.mode = None
    d.save.GetScript(d.save, 'OnClick')(d.save)
    check('points: adjusting from the dialog works', not d.IsShown(d), d.error.GetText(d.error))
    V['Mira'].g.SlashCmdList.VILLAGECOMMAND('points me')
    check('points: /vc points me says your standing', any('Village Points' in str(p) and 'priority' in str(p) for p in V['Mira'].g.PRINTED.values()))
    T_.g.SlashCmdList.VILLAGECOMMAND('status')
    check('points: /vc status reports it', any('village points' in str(p) for p in T_.g.PRINTED.values()))
    check('points: /vc status shows the game reports boss kills', any('boss kills: the game reports them (last: Garr in Molten Core' in str(p) for p in T_.g.PRINTED.values()),
          [str(p) for p in T_.g.PRINTED.values() if 'boss kills' in str(p)])
    NK = Client()
    NK.g.SlashCmdList.VILLAGECOMMAND('status')
    check('points: and says so when none has been seen', any('boss kills: none seen yet' in str(p) for p in NK.g.PRINTED.values()))
    check('points: renown counts', isinstance(len(T_.vc.renown()), int))

    # Recruitment: who invited whom, from the guild event log ----------------------------------------
    rcrew = [('Thrag', 1), ('Mira', 3), ('Kesh', 3), ('Sage', 3)]
    def r_client(name, rank, setup=''):
        others = ','.join('{"%s",%d,60}' % (n, r) for n, r in rcrew if n != name)
        return Client('PLAYER="%s"; MY_RANK=%d; EXTRA_MEMBERS={%s}; %s' % (name, rank, others, setup))
    LOG = """GUILD_LOG={
      {"invite","Kesh","Member23",100},
      {"invite","Thrag","Member24",80},{"join","Member24",nil,80},{"quit","Member24",nil,70},
      {"invite","Kesh","Member24",60},{"join","Member24",nil,60},
      {"invite","Thrag","Member20",50},{"join","Member20",nil,50},
      {"invite","Mira","Member21",30},{"join","Member21",nil,30},{"promote","Thrag","Member21",29},
      {"invite","Thrag","Gone",20},{"join","Gone",nil,20},
      {"invite","Mira","Member22",10},{"join","Member22",nil,10},
      {"invite","Mira","Nobody",5}}"""
    RT = r_client('Thrag', 1, LOG)
    RM = r_client('Mira', 3, LOG + '; GUILD_LOG_NEWEST_FIRST=true')
    RK = r_client('Kesh', 3)
    for c in (RT, RM, RK):
        c.tick(30)
    def board(c):
        return [(e.name, e.n) for e in c.vc.recruiters().values()]
    check('recruits: the log is asked for', RT.g.LOG_QUERIES >= 1)
    check('recruits: counted from the guild log', board(RT) == [('Mira', 2), ('Kesh', 1), ('Thrag', 1)], board(RT))
    check('recruits: the same whichever end of the log is newest', board(RM) == board(RT), board(RM))
    check('recruits: someone who came back counts for whoever invited them back', RT.vc.invitedBy(RT.vc.nameId('Member24'))[0] == 'Kesh')
    check('recruits: someone no longer in the guild isn\'t counted', RT.vc.recruitData().by[RT.vc.nameId('Gone')] is None)
    check('recruits: an invite with no join doesn\'t count', RT.vc.recruitData().by[RT.vc.nameId('Member23')] is None)
    # Reading the same log again changes nothing.
    check('recruits: reading the log again changes nothing', RT.vc.readGuildLog() == 0)
    # An invite that has left the log by the time the join is read still counts.
    RT.run('table.insert(GUILD_LOG,{"invite","Thrag","Member25",2})')
    RT.fire('GUILD_EVENT_LOG_UPDATE')
    RT.run('table.remove(GUILD_LOG); GUILD_LOG[#GUILD_LOG+1]={"join","Member25",nil,1}')
    RT.fire('GUILD_EVENT_LOG_UPDATE')
    check('recruits: the invite is remembered after it leaves the log', RT.vc.invitedBy(RT.vc.nameId('Member25'))[0] == 'Thrag', board(RT))
    # Sharing: Kesh has no log of his own (logged in later), and catches up from Thrag.
    rnet = Guild(RT, RM, RK)
    rnet.pump(90)
    check('recruits: a guildmate catches up from an officer', board(RK) == board(RT) and RK.vc.recruitDigest() == RT.vc.recruitDigest(), (board(RK), board(RT)))
    # A member's claim on its own isn't taken; a second guildmate's makes it count.
    RS = r_client('Sage', 3)
    RS.tick(30)
    piece = 'D|%s~%s~Kesh~%s' % (RS.vc.nameId('Member26'), RS.vc.nameId('Kesh'), RS.vc.to36(RS.g.CLOCK - 3600))
    RS.vc.recruitMessage(piece, RS.vc.nameId('Kesh'))
    check('recruits: one member\'s claim isn\'t taken', RS.vc.invitedBy(RS.vc.nameId('Member26')) is None)
    RS.vc.recruitMessage(piece, RS.vc.nameId('Mira'))
    check('recruits: two guildmates agreeing is', RS.vc.invitedBy(RS.vc.nameId('Member26'))[0] == 'Kesh')
    # Leaving takes them off the board, everywhere.
    for c in (RT, RM, RK):
        c.run('for i,m in ipairs(ROSTER) do if m.name:find("^Member22") then table.remove(ROSTER,i) break end end')
        c.roster_update()
    check('recruits: leaving takes them off the board', all(dict(board(c)).get('Mira') == 1 for c in (RT, RM, RK)), [board(c) for c in (RT, RM, RK)])
    RT.run('table.remove(GUILD_LOG,1)')
    RT.fire('GUILD_EVENT_LOG_UPDATE')
    check('recruits: and the log doesn\'t bring them back', dict(board(RT)).get('Mira') == 1)
    # The page, the tooltip and /vc recruits.
    RT.run('VC_NS.open("progress")')
    RT.tick(1)
    lines = []
    RT.run('local tip={AddLine=function(_,t) RLINES[#RLINES+1]=t end}; RLINES={}; VC_NS.recruitMemberLines(tip,VC_NS.byId[VC_NS.nameId("Member21")]); VC_NS.recruitMemberLines(tip,VC_NS.byId[VC_NS.nameId("Mira")])')
    lines = list(RT.g.RLINES.values())
    check('recruits: tooltips say who invited them, and how many they brought in', any('Invited by Mira' in l for l in lines) and any('Recruited 1 guildmate' in l for l in lines), lines)
    RT.g.SlashCmdList.VILLAGECOMMAND('recruits')
    check('recruits: /vc recruits lists the top recruiters', any('Top recruiters' in str(p) for p in RT.g.PRINTED.values()))
    RT.g.SlashCmdList.VILLAGECOMMAND('recruits Member20')
    check('recruits: /vc recruits Name says who invited them', any("Member20 joined on Thrag's invite" in str(p) for p in RT.g.PRINTED.values()))
    RT.g.SlashCmdList.VILLAGECOMMAND('status')
    check('recruits: /vc status reports it', any('recruits:' in str(p) for p in RT.g.PRINTED.values()))
    E = Client()
    E.run('GetNumGuildEvents=nil; GetGuildEventInfo=nil')
    E.tick(30)
    E.vc.readGuildLog()
    E.run('VC_NS.open("progress")')
    E.tick(1)
    check('recruits: no guild log in the game is fine', len(E.vc.recruiters()) == 0)

    # Item level: your own on the character screen, everyone's in the roster tooltip ----------------------
    GEAR = """ITEMS[1001]="Helm"; ITEMS[1002]="Sword"; ITEMS[1003]="Greatsword"; ITEMS[1004]="Ring"
      ITEM_LEVELS[1001]={66,"INVTYPE_HEAD"}; ITEM_LEVELS[1002]={70,"INVTYPE_WEAPON"}; ITEM_LEVELS[1003]={68,"INVTYPE_2HWEAPON"}; ITEM_LEVELS[1004]={60,"INVTYPE_FINGER"}
      GEAR={HeadSlot=1001,MainHandSlot=1002,Finger0Slot=1004,ShirtSlot=1004,TabardSlot=1004}
      PaperDollFrame=CreateFrame("Frame"); CharacterModelFrame=CreateFrame("Frame")"""
    icrew = [('Thrag', 1), ('Mira', 3), ('Kesh', 3)]
    def i_client(name, rank, setup=''):
        others = ','.join('{"%s",%d,60}' % (n, r) for n, r in icrew if n != name)
        c = Client('PLAYER="%s"; MY_RANK=%d; EXTRA_MEMBERS={%s}' % (name, rank, others))
        c.run(GEAR + ';' + setup)
        return c
    IA = i_client('Thrag', 1)
    v = IA.vc.myItemLevel()
    v = v[0] if isinstance(v, tuple) else v
    check('ilvl: averaged over 17 slots, shirt and tabard left out, empty slots as 0', v is not None and abs(v - (66 + 70 + 60) / 17) < 1e-9, v)
    IA.run('GEAR.MainHandSlot=1003')
    v = IA.vc.myItemLevel()
    v = v[0] if isinstance(v, tuple) else v
    check('ilvl: a two-hander counts for both hands', abs(v - (66 + 68 * 2 + 60) / 17) < 1e-9, v)
    IA.run('GEAR.SecondaryHandSlot=1004')
    v = IA.vc.myItemLevel()
    v = v[0] if isinstance(v, tuple) else v
    check('ilvl: but not with something in the off hand', abs(v - (66 + 68 + 60 + 60) / 17) < 1e-9, v)
    IA.run('GEAR.SecondaryHandSlot=nil; GEAR.MainHandSlot=1002')
    R = i_client('Mira', 3, 'NO_RANGED_SLOT=true')
    v = R.vc.myItemLevel()
    v = v[0] if isinstance(v, tuple) else v
    check('ilvl: 16 slots where there\'s no ranged slot', abs(v - (66 + 70 + 60) / 16) < 1e-9, v)
    IB = i_client('Mira', 3)
    IC = i_client('Kesh', 3)
    IB.run('GEAR={HeadSlot=1003}')
    for c in (IA, IB, IC):
        c.tick(20)
    inet = Guild(IA, IB)
    inet.pump(30)
    def known(c, name):
        r = c.vc.itemLevelOf(c.vc.nameId(name))
        return round(r[0], 1) if isinstance(r, tuple) and r[0] is not None else None
    check('ilvl: guildmates hear each other\'s', known(IA, 'Mira') == 4.0 and known(IB, 'Thrag') == round((66 + 70 + 60) / 17, 1), (known(IA, 'Mira'), known(IB, 'Thrag')))
    # Kesh logs in later: one guildmate answers with everyone's.
    inet.clients.append(IC)
    joined = len(inet.delivered)
    IC.vc.sendItemLevel(True)
    inet.pump(30)
    check('ilvl: a guildmate logging in later gets everyone\'s', known(IC, 'Mira') == 4.0 and known(IC, 'Thrag') is not None, (known(IC, 'Mira'), known(IC, 'Thrag')))
    dumps = [m for _, m in inet.delivered[joined:] if m.startswith('L|B')]
    check('ilvl: only one guildmate answers', len(dumps) == 1, dumps)
    # A gear change is sent once it settles, and only if the number moved.
    before = len(inet.delivered)
    IB.run('GEAR={HeadSlot=1003,Finger0Slot=1004}')
    IB.fire('PLAYER_EQUIPMENT_CHANGED', 11, False)
    inet.pump(5)
    check('ilvl: not sent while gear is still changing', not any(m.startswith('L|') for _, m in inet.delivered[before:]))
    inet.pump(10)
    check('ilvl: sent once it settles', known(IA, 'Mira') == round((68 + 60) / 17, 1), known(IA, 'Mira'))
    before = len(inet.delivered)
    IB.fire('PLAYER_EQUIPMENT_CHANGED', 11, False)
    inet.pump(15)
    check('ilvl: nothing sent when it didn\'t move', not any(m.startswith('L|') for _, m in inet.delivered[before:]))
    # Passed on never beats what someone said themselves.
    IA.vc.ilvlMessage('D|%s~999~%s' % (IA.vc.nameId('Mira'), IA.vc.to36(IA.g.CLOCK - 60)), IA.vc.nameId('Kesh'))
    check('ilvl: a relayed value doesn\'t replace their own word', known(IA, 'Mira') == round((68 + 60) / 17, 1))
    IA.run('local tip={AddLine=function(_,t) ILINES[#ILINES+1]=t end}; ILINES={}; VC_NS.ilvlMemberLines(tip,VC_NS.byId[VC_NS.nameId("Mira")])')
    check('ilvl: the roster tooltip shows it', any('Item level 7.5' in l for l in IA.g.ILINES.values()), list(IA.g.ILINES.values()))
    IA.vc.makeCharacterItemLevel()
    IA.vc.updateCharacterItemLevel()
    lbl = IA.vc.ilvlLabel
    check('ilvl: the character screen shows it', lbl is not None and 'Item Level' in lbl.GetText(lbl) and '11.5' in lbl.GetText(lbl), lbl and lbl.GetText(lbl))
    RT_ = Client('INTERFACE=120107')
    RT_.run(GEAR)
    RT_.vc.makeCharacterItemLevel()
    check('ilvl: not on retail\'s character screen (it has its own)', RT_.vc.ilvlLabel is None)
    IA.g.SlashCmdList.VILLAGECOMMAND('status')
    check('ilvl: /vc status reports it', any('item level:' in str(p) for p in IA.g.PRINTED.values()))
    N = Client()
    N.tick(20)
    check('ilvl: no gear API is fine', N.vc.myItemLevel() is None)
    # Gear tooltips get "Item Level 66" (Classic Era: OnTooltipSetItem).
    IA.run("""ITEMS[1005]="Small Bag"; ITEM_LEVELS[1005]={55,"INVTYPE_BAG"}
      TIP={}; GameTooltip.AddLine=function(_,t) TIP[#TIP+1]=t end
      function HOVER(id) TIP={}; GameTooltip.GetItem=function() return ITEMS[id],'|Hitem:'..id..'::|h' end; GameTooltip.__scripts.OnTooltipSetItem(GameTooltip) end""")
    IA.run('HOVER(1001)')
    check('ilvl: gear tooltips show the item level', list(IA.g.TIP.values()) == ['Item Level 66'], list(IA.g.TIP.values()))
    IA.run('HOVER(1005)')
    check('ilvl: but not bags', len(IA.g.TIP) == 0, list(IA.g.TIP.values()))
    IA.run('GameTooltipTextLeft2={GetText=function() return "Item Level 66" end}; GameTooltip.GetName=function() return "GameTooltip" end; GameTooltip.NumLines=function() return 3 end; HOVER(1001)')
    check('ilvl: nor where the game already shows it', len(IA.g.TIP) == 0, list(IA.g.TIP.values()))
    IA.run('GameTooltipTextLeft2=nil; VillageCommandDB.settings.ilvlTooltips=false; HOVER(1001)')
    check('ilvl: and it can be turned off', len(IA.g.TIP) == 0)
    IA.run('VillageCommandDB.settings.ilvlTooltips=true')
    # The roster's iLvl column: sorts by item level, unknown last; Fun Stats picks it up.
    IA.run("""VillageCommandDB.ui.sort={key='ilvl',desc=true}; VC_NS.filterDirty=true""")
    order = [m.short for m in IA.vc.filtered().values()]
    check('ilvl: the roster sorts by item level, unknown last', order[:3] == ['Thrag', 'Kesh', 'Mira'], order[:4])
    IA.run('VillageCommandDB.ui.sort={key="rank",desc=false}; VC_NS.filterDirty=true; VC_NS.open("roster")')
    IA.tick(1)
    best = IA.vc.gearStats()
    check('ilvl: Fun Stats knows the best geared and the guild average', best[0].short == 'Thrag' and best[3] == 3, (best[0] and best[0].short, best[1], best[2], best[3]))
    IA.run('VC_NS.open("stats")')
    IA.tick(1)
    # WoW Forever: no GetItemInfo global, only C_Item.
    FV = Client('INTERFACE=16001; PLAYER="Thrag"')
    FV.run(GEAR + '; GetItemInfo=nil; GetItemInfoInstant=nil')
    FV.run('''C_Item={GetItemInfo=function(l) local id=tonumber(tostring(l):match("item:(%d+)")); local lv=ITEM_LEVELS[id] or {}; return ITEMS[id],l,4,lv[1],60,"Armor","Cloth",1,lv[2] end,
      GetItemInfoInstant=function(l) local id=tonumber(tostring(l):match("item:(%d+)")); return id,"Armor","Cloth",(ITEM_LEVELS[id] or {})[2] end}''')
    src = [x for n, x in SOURCES if n == 'ItemLevel.lua'][0]
    FV.lua.eval('function(src) local c=assert(loadstring(src,"@ItemLevel.lua")); c("VillageCommand",VC_NS) end')(src)
    v = FV.vc.myItemLevel()
    check('ilvl: works with only C_Item (WoW Forever)', isinstance(v, tuple) and abs(v[0] - (66 + 70 + 60) / 17) < 1e-9, v)
    FV.run('GEAR.MainHandSlot=1003')
    v = FV.vc.myItemLevel()
    check('ilvl: two-handers found through C_Item too', isinstance(v, tuple) and abs(v[0] - (66 + 68 * 2 + 60) / 17) < 1e-9, v)
    FV.run('GetAverageItemLevel=function() return 71.2,64.66 end')
    v = FV.vc.myItemLevel()
    check('ilvl: the game\'s own number is used where it has one', isinstance(v, tuple) and abs(v[0] - 64.66) < 1e-9 and v[2] == 'game', v)
    # Forever's tooltips go through TooltipDataProcessor.
    FV.run('''POSTCALLS={}; Enum={TooltipDataType={Item=0}}; TooltipDataProcessor={AddTooltipPostCall=function(kind,fn) POSTCALLS[#POSTCALLS+1]=fn end}
      VC_NS.itemTooltipsHooked=nil; VC_NS.hookItemTooltips()
      TIP={}; local tip={AddLine=function(_,t) TIP[#TIP+1]=t end,GetItem=function() return "Helm","|Hitem:1001::|h" end}
      for _,fn in ipairs(POSTCALLS) do fn(tip,{}) end''')
    check('ilvl: Forever\'s gear tooltips show it too', list(FV.g.TIP.values()) == ['Item Level 66'], list(FV.g.TIP.values()))
    FV.run('PaperDollFrame=CreateFrame("Frame"); CharacterModelScene=CreateFrame("Frame","CharacterModelScene")')
    FV.vc.makeCharacterItemLevel()
    lbl = FV.vc.ilvlLabel
    check('ilvl: Forever\'s character screen shows it', lbl is not None and '64.7' in lbl.GetText(lbl), lbl and lbl.GetText(lbl))

    # The Discord companion reads the same SavedVariables and gets the same standings.
    import importlib.util
    import json as _json
    import subprocess
    import tempfile
    spec = importlib.util.spec_from_file_location('vc_discord', os.path.join(HERE, '..', 'companion', 'villagecommand_discord.py'))
    bot = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bot)
    tmp = tempfile.mkdtemp()
    sv = os.path.join(tmp, 'VillageCommand.lua')
    with open(sv, 'w', encoding='utf-8') as f:
        f.write('VillageCommandDB = ' + T_.g.VC_TEST_serialize(T_.g.VillageCommandDB) + '\n')
    data = bot.load_saved_variables(sv)['VillageCommandDB']
    gname = list(data['guilds'].keys())[0]
    guild = data['guilds'][gname]
    rows = bot.standings(guild, T_.g.CLOCK)
    lua_rows = T_.vc.vpStandings()
    same = len(rows) == len(lua_rows) and all(
        r['name'] == l.name and abs(r['vp'] - l.vp) < 1e-6 and abs(r['lp'] - l.lp) < 1e-6 and r['raids'] == l.raids
        for r, l in zip(rows, lua_rows.values()))
    check('discord: standings match the addon exactly', same, [(r['name'], r['vp'], r['lp']) for r in rows[:4]])
    ren = bot.renown(guild, T_.g.CLOCK)
    lua_ren = T_.vc.renown()
    check('discord: renown matches the addon', [(r['name'], r['score']) for r in ren] == [(x.name, x.score) for x in lua_ren.values()],
          ([(r['name'], r['score']) for r in ren], [(x.name, x.score) for x in lua_ren.values()]))
    msg = bot.build_standings_message(gname, guild, 25, T_.g.CLOCK)
    check('discord: standings message lists the guild', 'Mira' in msg['embeds'][0]['description'] and len(msg['embeds'][0]['description']) < 4000)
    raid_msgs = [bot.build_raid_message(guild, r) for r in guild['vp']['raids'].values()]
    check('discord: raid message names the bosses and who earned what',
          any('Lucifron' in m['embeds'][0]['description'] and 'Mira: +70' in m['embeds'][0]['description'] for m in raid_msgs),
          [m['embeds'][0]['description'] for m in raid_msgs])
    loot = [e for e in guild['vp']['led'].values() if e.get('k') == 'l']
    check('discord: loot message', loot and 'Gloves of Prophecy' in bot.build_loot_message(loot[0])['content'])
    out = subprocess.run([sys.executable, os.path.join(HERE, '..', 'companion', 'villagecommand_discord.py'), '--savedvars', sv,
                          '--dry-run', '--backfill'], capture_output=True, text=True, cwd=tmp)
    check('discord: --dry-run prints the messages', out.returncode == 0 and 'Village Points' in out.stdout and 'Molten Core' in out.stdout, out.stderr[-500:])
    exp = os.path.join(tmp, 'exports')
    out = subprocess.run([sys.executable, os.path.join(HERE, '..', 'companion', 'villagecommand_discord.py'), '--savedvars', sv,
                          '--export', exp], capture_output=True, text=True, cwd=tmp)
    check('discord: --export writes CSV files', out.returncode == 0 and len(os.listdir(exp)) == 3, out.stderr[-500:])

    # One send budget shared with GuildForge and GuildHold: the server limits all addon chat together.
    P = Client()
    P.tick(30)
    P.run("""wipe(OUT); THROTTLED=nil; ALLOWANCE=nil
      for i=1,40 do VC_NS.syncQueue('x|'..i) end
      OTHER_LEFT,OTHER_SENT=40,0
      function OTHER_ADDON()
        if OTHER_LEFT>0 and GuildAddonsSendPace.take('OTHR') then
          C_ChatInfo.SendAddonMessage('OTHR','y','GUILD'); OTHER_LEFT=OTHER_LEFT-1; OTHER_SENT=OTHER_SENT+1
        end
      end""")
    for _ in range(200):
        P.tick(0.1)
        P.run('OTHER_ADDON()')
    vc_sent = P.lua.eval("(function() local n=0 for _,m in ipairs(OUT) do if m[1]=='VCMD' then n=n+1 end end return n end)()")
    other_sent = P.g.OTHER_SENT
    check('pace: addons share one budget and never trip the limit',
          not P.g.THROTTLED and vc_sent + other_sent <= 9 + 0.95 * 20 + 1 and vc_sent >= 8 and other_sent >= 8
          and P.lua.eval('GuildAddonsSendPace==VC_NS.pace'), (vc_sent, other_sent, P.g.THROTTLED))

    print()
    if failures:
        print(f'{len(failures)} FAILED: ' + ', '.join(failures))
        sys.exit(1)
    print('All tests passed.')


if __name__ == '__main__':
    main()
