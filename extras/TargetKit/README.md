# TargetKit

Three one-key target helpers for WoW: Forever, each as a macro the addon makes for you. It's our own addon, kept in
this repo for later changes. It is **not part of the WoW Forever Money app**: the app only installs
`addon/ForeverMoneyBridge`, so TargetKit never reaches the app or anyone else's install.

## The request, revised (2026-11-27)

The user's words: "create a new addon that should not be included in the gea app, but should live in our repo for
further adjustments later maybe: the addon should have these three macros, one for targeting desired targets (to find
specific targets, npcs, players etc). should start with closest and cycle through available if possible. dead mobs
should be skipped, but dead players or npcs should count too (if mobs and npcs cant be differentiated, skip dead npcs
too). pickpocket macro should always target the closest pickpocketable target available and sap + pickpocket. pvp sap
macro should always target closest target available as closest as physically possible and sap (should work on both
npcs and enemy players, but enemy players should have priority), and if you can add mouseover interaction for simple
sap that would be awesome, but it's ok if you can't. revise the prompt". Then: "the pvp sap is especially needed for
sapping invisible targets, useful in battlegrounds against rogues for example" and "sap does not break stealth".
Later the same day: "maybe a minimap button would be nice too, for rebinding the macros (key combinations, key + key,
should be accepted), also an option to input the mob that should be targeted for the target macro would be nice, or
an option to set to current selected target would be nice too" and "being able to create a macro to /use_addon_target,
/use_addon_pickpocket, /use_addon_sap (command names are placeholders) would be nice, so I can have them on my action
bars".

Revised:

> Make an addon, TargetKit, kept in the repo under `extras/` and never installed by the app. It creates three macros
> (one press = one action, as WoW requires):
>
> 1. **TK Find**: targets units from a find list I keep with `/tkit add <name>` (part of a name is enough; `/tkit add`
>    alone adds my target). Closest first; pressing again within a few seconds goes to the next closest until all
>    have been visited, then starts over. Dead mobs are skipped. Dead players count, and dead NPCs count when the game
>    shows them as friendly; a dead neutral or hostile unit could be a mob, so it is skipped. Units too far for a
>    nameplate, or dead ones without one, are found by name as a fallback.
>    (1.4.3, what Forever allows: an addon can't target a unit by its nameplate, only by name, which gives the
>    closest of that name in any direction, or with the game's Tab, which only goes through what's in front of you
>    and fairly near, every enemy. 1.4.5, the user's call after trying Tab: "if it's too messy let's just drop
>    cycling". So TK Find only targets by name, so only what's on the list: the closest match; with one of them
>    targeted, the next name from the list that's in sight. Mobs that share a name: always the closest.)
> 2. **TK Pickpocket**: targets the closest humanoid I can rob (attackable, not a player, alive, not in combat, not
>    pickpocketed yet), then Sap and Pick Pocket in one press (Sap doesn't break stealth on Forever). If one of the
>    two was still on cooldown, the next press on that unit does the missing one; after that it moves on to the next
>    closest. Units already robbed are remembered for 2 hours.
> 3. **TK Sap** (for PvP, above all stealthed players in battlegrounds): my mouseover enemy first. Else the closest
>    enemy player in Sap range that isn't in combat; else the game's own nearest enemy player, which is the only way
>    to catch a stealthed player the game has just revealed (they have no nameplate, so no addon can see them); else
>    the closest NPC in Sap range; else the game's nearest enemy.
>
> Within WoW's rules: an addon can't choose a target by itself, and can't change a macro in combat. Sap and Pick Pocket
> are used out of combat anyway; in combat the macros fall back to the game's own targeting. "Closest" can only mean
> the nearest range band the game reports (Pick Pocket's range, Sap's, 10, 11, 28 yards, further); within a band, the
> unit whose nameplate is lower on the screen.
>
> 4. **A minimap button** opens a TargetKit window: a key for each macro (Set, then press it: one key with Shift, Ctrl
>    or Alt if I like, or mouse button 3 to 5, or the wheel; WoW can't bind two ordinary keys pressed together), and
>    the find list (type a name and press Enter, or **Add my target**; each name with Remove). Keys are kept through
>    relogs and don't overwrite my own bindings: clearing one gives the key back.
> 5. **On my bars:** the three macros. (Asked for: a line of my own for my own macros. Not possible since 1.4.0: an
>    addon's own slash command can't target or cast, and on Forever the game doesn't run a `/click` from a macro into
>    an addon's secure button, so the choice has to be in the TK macros themselves.)

## Using it

- WoW needs a **full restart** (not `/reload`) to see a new addon; then tick TargetKit in the AddOns list.
- **The window:** click the Sap icon on the minimap's edge (or type `/tkit`). Keys: click **Set** next to a macro and
  press the key (Shift-F, Ctrl-Alt-3, mouse button 4, Ctrl + wheel down...); **Clear** gives the key back. The key
  works while TargetKit is loaded and your own binding for it comes back when you clear it. Find list: type a name
  (part of one is enough) and press Enter, or **Add my target**; **Remove** takes one off; the wheel scrolls a long
  list. Drag the minimap button to move it; `/tkit minimap` hides it or brings it back.
- **How a press works (1.4.0):** out of combat TargetKit looks around five times a second and writes its choice
  into the three macros themselves ("/targetexact Name" and the spell), at most every 0.4 s
  while nothing is pressed, at once after a press so the next one gets the next unit, and not while the game's Macros
  window is open. A press runs what's written, with no addon code in between. Just before combat each macro gets its
  fixed text (the game's own targeting), since macros can't change in combat. Units seen only as your mouseover or a
  soft target (a friendly player with friendly nameplates off, say) are targeted by their exact name, because the
  mouse is somewhere else by the time you press. When TargetKit sees nobody from your list, TK Find targets by name
  ("/cleartarget", then "/target name" for each name, your first entry last so it wins); the game then takes the
  closest unit of that name, which can be a corpse. Each macro's last line clicks a marker button so
  the log sees the press (TK Sap's mouseover Sap ends its macro early, so that press shows only by its cast).
  Before 1.4.0 the macros held `/click TKFind` on a secure button that held the choice; the 1.3.0 log showed the game
  ran the macro's first line on every press but never that button's macro.
- **What Forever doesn't allow (1.4.2, from the log):** an addon can't ask a nameplate where it is on screen, so
  within one range band TargetKit goes round in a steady order instead of lowest-on-screen first (before 1.4.2 that
  refusal made every look fail: TK Find went "closest, none, closest", and failed whenever CorpseGlow lit a corpse,
  since that gives the corpse a nameplate). And within one press, a macro's [conditions] see the target you had
  before it, so the macros never put "/cleartarget" before a "[noexists]" line. TK Sap's lines, when it doesn't have
  an enemy player in Sap range in sight: no attackable target, the game's nearest enemy (or the NPC in Sap range
  TargetKit sees); then, unless you already target a living enemy player, the game's nearest enemy player, which wins
  if there is one; then Sap.
- **TK Sap and the closest enemy player (1.4.6):** an enemy player TargetKit sees in Sap range (by nameplate, or as
  your soft enemy target) is targeted by name and sapped, whoever you have targeted; players' names are unique, so
  it's exact. An enemy player you target who is further off than Sap's range isn't kept: the macro clears it (or
  takes the NPC in Sap range) and then the game's nearest enemy player. The macro is rewritten at once when the
  enemy player to Sap changes, and TargetKit looks again as soon as a nameplate appears or your soft enemy target
  changes, instead of waiting up to 0.4 s. What no addon can do: Sap a stealthed player the game shows you no
  nameplate or soft target for; your mouse over him still works (the mouseover Sap line comes first).
- **TK Sap in battlegrounds (1.4.8, 1.4.9):** there the game hides enemy units' ids from addons ("secret" values;
  before 1.4.8 that broke every look, and the macro kept a far enemy player: "Out of range" on every press). Their
  names and range still read, so TargetKit knows them by name (1.4.9) and targets the closest enemy player in Sap
  range by name. When it can't (nobody in Sap range in sight, or the range hidden too), your target is kept only if
  it's known to be in Sap range; else `/cleartarget` and the game's nearest enemy player. That last one is the game's
  own pick, not the physically closest: the user's log had it take the same out-of-range player on every press, which
  is why TargetKit measures and names instead. Your mouseover still comes first.
- **TK Sap, from the Arathi Basin logs (1.5.1):** the game never answered Sap's range for players there (most are in
  combat), so the 10 yd band counts as Sap range. When the closest enemy player isn't your target, the macro clears,
  asks for the game's nearest enemy player, and then names TargetKit's choice; the last line that finds someone wins,
  so the name wins if the game takes it and the game's pick stands if it doesn't (one try, `/targetexact Rayna-Moonwell`,
  didn't take). Players on Forever have a first and a last name, and the game gives addons the last name in a
  separate field (1.5.2: until then TargetKit wrote "First-Last", which is nobody's name). So a player is written
  twice: the looser `/target First` first, unless another player with that first name is in sight, then
  `/targetexact First Last`, which wins when the game takes it. If the closest
  enemy player is your target already, it's just Sap. Nobody in Sap range: the closest one TargetKit sees within
  28 yd, by name; only further than that, the game's pick alone.
- **TK Sap's order now (1.5.3; the user: "ideally fading rogues should be highest priority out of all rules"):**
  1. your mouseover enemy; 2. a stealthed enemy player TargetKit sees (a Stealth, Vanish, Prowl or Shadowmeld effect
  on him), within 28 yd, kept once he's your target; 3. the closest enemy player in Sap range (melee range first,
  then up to 10 yd); 4. the closest humanoid NPC in Sap range, or your target when known to be in Sap range; 5. from
  scratch: in a battleground or arena the game's nearest enemy player, anywhere else (with no enemy player in sight)
  the game's nearest enemy, mobs too (1.5.5). In a battleground an NPC choice also gives way to an enemy player the
  game finds; elsewhere it doesn't.
  Number 5 is what catches a rogue as he fades in: in the user's Arathi Basin log TargetKit saw nobody (no nameplate
  yet) and the game's pick took him. What no addon can do: put a rogue TargetKit can't see yet ahead of another player
  it does see in Sap range; then your mouse over the rogue is the way.
- **TK Find skips corpses (1.5.9, the user: "target macro does not skip dead mobs"; 1.5.11, the user: "i am looking
  for black slayers but when spamming the find macro I get other targets as well, like Felbeasts"):** by name the game
  takes the closest unit of that name, and right after a kill that's the corpse (TargetKit can't see corpses: no
  nameplate). 1.5.9 then used the game's Tab, `/targetenemy [dead,nohelp]`, which takes the nearest living enemy
  whatever its name: the 1.5.10 log showed press after press go "none", "Black Slayer" (the corpse), "Felbeast".
  Since 1.5.11 TK Find never targets a mob off your list:
  - The Tab line is only written when Tab can't land off the list: TargetKit sees a living enemy on your list, every
    other living enemy it sees is on the list too, the game hides none of them, and enemy nameplates are on (Tab goes
    through the enemies whose nameplates show). Never in the by-name macro (none of your list in sight) or in combat.
  - Then `/cleartarget [dead,nohelp]`: a corpse still targeted is let go of, so you end with no target rather than a
    corpse or another mob. A living one further off than the corpse can't be reached by name past it: get closer to it
    (it becomes the closest of its name) and press again. The log says which way each press went and why.
  Dead friendly players and NPCs on your list stay targeted. The log warns if a press still ends on a corpse.
- **TK Find's skull (the user: "make it so target macro adds skull marker too"):** TK Find's macro ends with
  `/tm !8`, after its targeting lines: the skull raid marker on whatever it targeted. The `!` sets it and never
  toggles it off, so pressing again keeps it (the user's RXPGuides targeting macro uses `/tm !7` the same way).
  1.5.7 set it from addon code instead, which Forever forbids ("ADDON_ACTION_FORBIDDEN" on every press); 1.5.8 uses
  the macro line. `/tkit skull` turns it off and back on (saved). In a raid group (battlegrounds too) marking needs
  leader or assist; solo or in a party anyone can.
- **TK Pickpocket and your mouseover (1.5.5):** just before its casts, TK Pickpocket targets your mouseover enemy if
  there is one, so hovering a mob and pressing robs that one. That's the way where the game hides the mobs from
  TargetKit (Alterac Valley: no names, no ids, so it can't see a single NPC and falls back to the game's nearest
  enemy).
- **Dungeons (1.5.10, from the user's Blackrock Depths log):** dungeons hide the mobs from addons like Alterac
  Valley does (no ids, no names, no distance), so TargetKit sees none of them and TK Pickpocket runs on the game's own
  targeting: the nearest enemy in front of you, then Sap and Pick Pocket. That worked: Pick Pocket went off 177 times
  in 189 presses. What TargetKit can't do there: pick the closest humanoid, skip non-humanoids, or remember whom you
  robbed (7 presses met a mob robbed already). Your mouseover still comes first, so hovering a mob picks it. The log
  now says "a unit the game hides" for such a mob (until 1.5.9 it said "none", as if there were no target), names your
  soft target when a cast went there, and a press that saw nobody says how many units the game hid.
- **TK Pickpocket walking past a group (1.4.7):** a press goes to the one next to you, never the one you left behind.
  Your target, if it can be robbed and is in Sap range, is the one; else the closest one you can rob, by name. The
  "finish the missing half" rule (Sap or Pick Pocket was still on cooldown) only holds while that mob is still in
  range for the missing spell. With nobody to rob in sight, a target out of Sap range is let go of (the game's
  nearest enemy instead). By name the game takes the closest mob of that name, so in a camp of one name the one you
  just robbed would be taken again: then another name in Sap range, else the game's Tab to the next enemy in front
  of you. The macro is rewritten at once when its choice changes, like TK Sap's.
- **On your bars:** the three macros are under Escape > Macros, General tab: drag **TK Find**, **TK Pickpocket** and
  **TK Sap** to your bars and leave their text as it is (TargetKit rewrites it). A key set in the window runs the same
  macro, so it works without the macro being on a bar.
- `/tkit add <name>`, `/tkit remove <name>`, `/tkit list`, `/tkit clear`: the find list from chat.
- **The log**, always on: every press (which macro, every unit it saw and why it took or passed over each, the macro it
  ran), what came of it in the next 2 seconds (the game's error line such as "Out of range.", the cast, the new
  target), the game settings that matter at login (act on key down, nameplates, soft targeting), the macros and keys
  it made (each key checked to really run the macro), anything the game blocked, and every error with where. Since 1.2.1 each press also records what the game itself ran for it (its targeting and casting
  functions, watched without getting in the way) and where your target went. Since 1.4.0: when a macro chose a unit
  and your target isn't that unit 0.3 s later, the log says so ("chose a target, but the game didn't target it");
  the first write of each macro in a session is logged, and a warning if the game keeps a
  different text than was written, and TK Find notes when nobody on your list is near enough.
- **Chat stays quiet (1.4.1):** what TargetKit notices by itself (nobody near, warnings, errors, the macros made) goes
  to the log only. `/tkit chat` shows it in chat too (kept through relogs; `/tkit chat` again turns it off). Answers
  to what you type (`/tkit list`, `/tkit add`, `/tkit log`, `/tkit help`) still show in chat, and what you do in the
  window shows on its bottom line.
  `/tkit log` shows the last 15 lines (`/tkit log 40`, `/tkit log clear`); the last 2000 are kept
  in the saved file, written on `/reload` or logout. When something doesn't work, `/reload` and say so.
- `/tkit macros` makes the three macros again if you deleted them; `/tkit forget`
  clears whom you robbed; `/tkit debug` prints, on every press, what it chose and the macro it ran (off after every
  `/reload`); `/tkit chat` (above); `/tkit help`.
- Nameplates matter: the addon sees units through them (enemy nameplates for mobs and players, friendly ones for
  NPCs), plus your target, mouseover, soft targets, focus and group. It can't target through them: Forever refuses
  "/target nameplateN" in a macro (1.4.3), so every choice is written by name, and the game takes the closest unit
  of that name, in any direction, nameplate showing or not. So TK Find can't go round mobs that share a name: it
  takes the closest one. With several names on your list, each press goes to the next name in sight. (1.4.3 and
  1.4.4 went round same-named mobs with the game's Tab, but Tab goes through every enemy in front of you whose
  nameplate shows, so it landed on other mobs and missed ones behind you; 1.4.5 dropped it.)

## Limits (the game's, not choices)

- No exact distances: range bands only. The game answers addons only "would this spell reach?": Pick Pocket's range
  (NPCs) or melee range by Sinister Strike (players, 1.5.0), about 5 yd; Sap's; then duel (10 yd), trade (11 yd),
  follow (28 yd), further. Within a band the order is steady but not by distance (Forever won't let addons measure
  nameplates on screen). Ranges are Classic's, not checked on Forever.
- The game's own `/targetenemy` and `/targetenemyplayer` (Tab) take what the game rates best in front of you, not
  the physically closest (the user's Arathi Basin log: the same out-of-range player on about 30 presses), so TK Sap
  only falls back to them when it can't measure anyone in Sap range.
- Cost: a look out of combat five times a second (and when a nameplate appears, at most every 0.1 s); every 5
  minutes the log says how many looks there were and how long they took (`perf:` lines).
- Keys: one key with Shift, Ctrl, Alt, or a mouse button or the wheel; two ordinary keys together can't be bound.
  Keys can't change in combat.
- An addon's own slash command can't target or cast, and a macro can't change in combat: in combat the macros hold
  the game's own targeting. A macro is at most 255 characters, so a long find list is cut to the names that fit.
- A macro of your own can't run TK Find's choice (no `/click` into an addon's secure button runs on Forever, and the
  game doesn't run a macro from inside another): use the TK macros, or keys.
- A stealthed player is invisible to addons until the game reveals them, and even then has no nameplate. TK Sap
  hands that case to the game's own nearest-enemy-player targeting, which does see them.
- Sap and Pick Pocket on Forever: Sap doesn't break stealth (the user, 2026-11-27). Whether Pick Pocket shares the
  global cooldown isn't checked; the "next press does the missing one" rule covers both cases.

## Tests

`python -m unittest tests.test_targetkit_lua` (Lua 5.1 through lupa; `tests/targetkit_harness.lua` stands in for WoW).

## Install or update

Copy this folder into WoW's AddOns folder (the app doesn't):

```powershell
Copy-Item -Recurse -Force extras\TargetKit "C:\Games\World of Warcraft\_forever_\Interface\AddOns\"
```
