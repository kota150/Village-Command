<!-- Paste everything below this line into the CurseForge project description (Markdown mode). -->

# Village Command

**Run your guild from one window.**

Village Command is a guild overview and progression suite. See everyone who's online, plan events with signups and attendance, run a guild bounty board, keep the roster tidy with notes and officer notes, promote or demote one member or fifty at once (Classic Era only), and watch the guild grow with progression tracking and fun stats. It comes with **[GuildForge](https://www.curseforge.com/wow/addons/guild-forge-guild-profession-tracker)** (professions) and **[GuildHold](https://www.curseforge.com/wow/addons/guildhold-guild-bank-sharing)** (guild bank), all in the same window.

Built for **WoW Forever**. Also works on **Classic Era** and **Retail**.

> **On WoW Forever, Village Command can't promote, demote or change notes.** Blizzard only lets the game's own guild window (J) change ranks, public notes and officer notes on Forever, and blocks every addon from doing it. On Forever you can see, search and track ranks and notes in Village Command, but **change them in the guild window**. The one exception is the **Promote helper** on the Promotions tab: it can promote people on your checklist, a few per click, by having the game run its own `/gpromote` command. There is no way around it for demoting or notes. Mass promote, demote and note changes work on **Classic Era**.

![The Overview dashboard: class mix ring, online and level-cap gauges, the week's climbers on a podium and the race to the cap](https://raw.githubusercontent.com/kota150/Village-Command/main/docs/screenshots/overview.webp)

## Personal briefing

### Weekly agenda and event preparation

Open **Agenda** with `/vc agenda` or `/vc week`. The seven days start today in local time. Click a day to focus it and click it again to see the week. Orange marks days with unanswered invitations or tentative replies. The cards filter the week by confirmed roles, invitations to decide and pinned events.

Open an event to pin it or tick off repairs, consumables and travel. These checks belong to your character. They are manual reminders and do not broadcast your progress. **New event** uses the selected day. Leaders and officers can use **Copy next week** to start a fresh draft with the same details. Review the time and save to publish it. Attendance and signups stay with the original event.

**Plan supplies** opens GuildHold with your linked GuildForge list, active item hunts and personal targets. If no list is linked, the active shopping list is used. No bank request is posted by opening the plan.

### Event plans and supply conflicts

Choose **Plan & check in** on an event or open `/vc briefing`. Set tank and healer targets to see the remaining gaps and whether the group has enough open spots. Targets are personal to your character and guild. They do not change anyone’s signup.

**Link supplies** connects one of your three GuildForge lists to that event. Browsing events leaves the active shopping list alone. **Open list** switches GuildForge to the linked list. **Reset plan** clears only the local targets and link.

If your hunts and crafting list both count the same stack, the briefing shows the amount you would be short after doing both. The briefing also opens GuildHold’s incoming deliveries and stock warnings.

### Getting started

Open **My briefing** on Overview or type `/vc briefing` or `/vc today`. Step through events, change your signup, see open spots and compare confirmed roles with the actual guild members in your party or raid. Click an online absentee to open a whisper. Leaders and officers can record the group with **Take attendance**.

Active hunts share your bag stock in deadline order. If two bounties need three cloth each and you have four, the first shows ready and the second gets one. This estimate does not reserve or send items.

Check your Village Points and priority rank, then open craft orders, the current shopping list or your bank duties from the same page. GuildForge and GuildHold provide those sections independently. Use **Refresh briefing** after changes in another window.

## A dashboard that shows how everyone's doing

- **Class mix** as a beaded ring, and dot gauges for **who's online** and the **level-cap club**.
- **Climbers of the week** on a podium, and the **Race to the cap** leaderboard.
- **A typical day** line graph, a **weekly rhythm** heat map, the **Hall of fame**, levels gained per day and the level spread.
- Who's online as a compact grid. Click anyone to open them in the roster.

## Level-up celebrations

- A raid-warning style **congratulations** on your screen when a guildmate reaches level 20, 40 or 50 (your choice of levels).
- A **big banner with fireworks** and the level-up fanfare when someone hits the level cap.
- Turn any of it off, or change the levels, under Settings > Celebrations.
- **Minimap button** (a guild tabard) with a green badge counting guildmates online; hover it for who.

## Events with signups and attendance

- Plan a **raid, dungeon run, PvP night or get-together**. Guildmates sign up as **tank, healer or damage**, or say maybe or can't.
- See who's coming in each role and **which classes**, at a glance.
- **Reminders** in chat 15 minutes before, and at the start.
- **Attendance** taken from the leader's raid or group, on its own 15 minutes in. **Regulars** shows who turns up most.
- **Announce in guild** for guildmates without the addon.

## Bounty board

- **Post a bounty**: shift-click an item or type what you need, set how many, a gold reward and how long it stays up.
- Guildmates click **I'm on it**. For items, their bag count shows as they collect.
- Mark it **done**, name who earned it, and they climb the **Bounty hunters** leaderboard.
- Shared with the whole guild, and caught up at login, even for those who were offline.

## Village Points: raid points and loot priority

- **Earn Village Points by raiding**: on time, every boss kill. **Loot costs Loot Points**, suggested from the item's level and slot.
- **Priority = Village Points ÷ Loot Points**, the same for everyone, fading 10% a week. Hover anyone to see why they have what they have.
- **Fair by design**: nothing is sent inside the raid. Everyone's addon keeps notes and compares them once you're out. Yes/no questions go by majority vote and times by the median, so one disconnect or one edited addon can't change the result. Only officers award loot or change points.
- Officers: award loot, adjust, bench, undo, and set every rule.
- **Renown**: a community score for events, bounties and levels, never used for loot.
- A **Discord companion** (in the GitHub repository) posts the standings, every raid and every loot award.

## The whole roster, in one fast list

- Class-colored names, level, item level (sortable), rank, zone (or how long since they were last on), public note and officer note.
- **Search** names, notes, officer notes, zones, classes and ranks. **Filter** to online only, one rank, a level range, or members away 14, 30 or 90+ days. Click a column to sort.
- **Click a member** to see their notes and rank. On **Classic Era** you can edit the notes there and promote or demote; on **WoW Forever** they're read-only (use the guild window). **Right-click** to whisper or invite.
- Big guilds scroll smoothly: only the rows on screen are drawn.
- **Item level** in every guildmate's tooltip, shared between guildmates running Village Command, and your own on the character screen (Classic Era and WoW Forever). Every piece of gear shows its item level on its tooltip too.

## Mass promote, demote and notes (Classic Era only)

Tick members, shift-click a range, or tick everyone your filters show, then:

- **Promote**, **Demote** or **Set rank** for all of them at once.
- Set **public notes** or **officer notes**: replace, add to the end, add to the start, or clear. `{date}`, `{level}`, `{rank}`, `{class}` and `{name}` fill in for each member, with a preview before you apply.

It asks first and names who's affected, sends changes one at a time so the server takes every one, waits out combat, and can be cancelled part way. It follows the game's rules: you can only move members ranked below you, and anyone your rank can't change is skipped with the reason.

**Not on WoW Forever.** None of the above works on Forever: Blizzard blocks addons from promoting, demoting and changing public or officer notes there, so the roster drops the tick boxes and mass actions and points you to the guild window (J). The only rank change Village Command can make on Forever is through the **Promote helper**, which has the game run `/gpromote` from your clicks. If the game blocks an action anywhere else, Village Command stops, says so once, and greys that action out with the reason.

## Shared history

- Guildmates running Village Command compare notes at login, so days in the guild, level history and the activity feed cover **everyone's** playtime.
- Light on chat: a short hello, and only when histories differ, a few dozen small messages at the game's pace.
- Joins, leaves and rank changes are only taken from ranks you trust. Turn it off any time.

## Promotion checklist

- Set rules like **Genin -> Chunin: level 20+, 14+ days in the guild, online in the last 7 days**, and the **Promotions** tab lists everyone who qualifies, online members first.
- On WoW Forever, the **Promote helper** promotes the next few people on the list with each click, and learns how many the server takes at once. On Classic Era, **Promote all** does the whole list. Each member drops off the list as the roster shows their new rank, and the week's promotions are listed under the rule.
- Right-click someone to skip them, or switch a rule off without losing it. Ready members say so in their tooltip, and the minimap tooltip counts them.

![The Promotions tab: promotion rules with who's ready, and Turn off, Edit, Delete and Promote helper for each](https://raw.githubusercontent.com/kota150/Village-Command/main/docs/screenshots/promotions.webp)

## Progression

- **Milestones:** roster size, members at the level cap, average level, and professions covered.
- **This week:** levels gained, new members and leavers, promotions, and the most online at once.
- **Top climbers** over 7 or 30 days, and an **activity feed** of joins, leaves, level milestones and rank changes.
- **Top recruiters:** who brought in the guildmates who are still here, read from the game's own guild event log and shared between guildmates so it outlives the log. Leaving takes a recruit off the board. Member tooltips say who invited them, and `/vc recruits` lists the board in chat.

## Fun stats

- **Peak online**, **busiest hour**, today's **hot spot** and the **rarest class**.
- Superlatives: **Ding champion**, **Night owl**, **Early bird**, **Always around**, **Fresh blood**, **Wanderer**, **Best geared**, **Guild item level**, **Top recruiter**, **Alt army** (from "Alt of ..." notes), **Blank slates** and **Achievement hunter** (Retail).
- Charts of who's online by hour, and the guild by class, level and rank.

History is recorded by your own client as it sees the roster, so these fill in over the days you play. It stays on your PC; turn it off or reset it in Settings.

![Fun Stats: peak online, busiest hour, hot spot, rarest class, superlatives and online by hour](https://raw.githubusercontent.com/kota150/Village-Command/main/docs/screenshots/fun-stats.webp)

## With GuildForge and GuildHold

Both install with Village Command from the CurseForge app. If you install by hand, Village Command works without them. With them:

- **[GuildForge](https://www.curseforge.com/wow/addons/guild-forge-guild-profession-tracker):** a **Professions** page with each profession's members, top skill and online crafters, crafters online right now, and professions in every member's tooltip.
- **[GuildHold](https://www.curseforge.com/wow/addons/guildhold-guild-bank-sharing):** a **Guild Bank** page with bank gold and its 14-day history, bank toons and tabs, open requests, and buttons straight to the bank's Requests, Ledger and Goals. Bank toons are tagged in the roster.

## Getting started

1. Install Village Command and log in. The CurseForge app installs GuildForge and GuildHold with it.
2. Open it from the guild tabard on the minimap, the AddOns menu, or `/vc`.
3. Tick **Show offline** on the Roster page so Village Command can see the whole guild (and notice who leaves).

Anyone can browse; promoting, demoting and editing notes follow your guild rank's permissions.

| Command | What it does |
| --- | --- |
| `/vc` | Open or close the window |
| `/vc roster`, `/vc promotions`, `/vc progress`, `/vc stats`, `/vc forge`, `/vc bank` | Open a page |
| `/vc online` | List who's online in chat |
| `/vc cancel` | Stop a mass change part way |
| `/vc status` | Show what your rank is allowed to change |

Found a bug or have an idea? Leave a comment here on CurseForge.
