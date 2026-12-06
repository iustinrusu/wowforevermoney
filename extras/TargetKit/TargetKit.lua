-- TargetKit: three one-key target helpers for WoW: Forever, each a macro the addon makes for you.
-- Not part of the WoW Forever Money app: it lives in the repo's extras/ folder and the app never copies it.
-- The request it follows (revised): extras/TargetKit/README.md.
--
--   TK Find        your find list (/tkit add <name>): the closest match, by name. With one of them targeted, the next
--                  name from the list that's in sight; never the game's Tab, which lands on other mobs (1.4.5).
--                  Dead mobs are skipped; dead players count, and dead friendly NPCs (a dead neutral or hostile unit
--                  could be a mob, so it is skipped).
--   TK Pickpocket  the closest humanoid you can rob (attackable, not a player, alive, not in combat, not pickpocketed
--                  yet): Sap, then Pick Pocket, in one press (Sap doesn't break stealth on Forever: the user, 2026-11-27).
--                  If one of the two was still on cooldown, the next press within 10 s on that unit does the other,
--                  while it's still in range for it; walked on, the closest one again, never the old target (1.4.7).
--   TK Sap         your mouseover enemy first. Else the closest enemy player in Sap range the addon can see, whoever
--                  you have targeted; else the game's own nearest enemy player (an enemy player you target further off
--                  than Sap's range is let go of first, 1.4.6); else the closest NPC in Sap range; else the game's
--                  nearest enemy. The macro is rewritten at once when the enemy player to Sap changes (1.4.6).
--
-- How, within WoW's rules: an addon may never pick a target by itself; only a key press running a macro can, and a
-- macro can only be changed out of combat. So out of combat, five times a second, the addon looks at every unit it can
-- see (nameplates, target, mouseover, soft targets, focus, your group), ranks them and writes its choice into the three
-- macros themselves (EditMacro): "/target nameplate7" and the spell. A press runs whatever is written then, with no
-- addon code in between. In combat, or when it finds nothing, a macro holds a fixed text made only of the game's own
-- targeting. The keys you set in the TargetKit window run the same macros.
-- 1.4.0 (the user: "still cant target friendly saved targets with the macro"). Until 1.3.0 each macro was
-- "/click TKFind" on a secure button holding the choice. The 1.3.0 log showed the game ran the macro's first line (a
-- /click on a plain button) on every press, but never the secure button's macro after it, so the choice never ran.
-- There is no secure button any more: the choice is in the macro, the way RXPGuides keeps its targeting macro on
-- Forever. The mouseover and soft targets move with the mouse and camera, so they are written by name (/targetexact).
-- 1.4.2 (the user: TK Find on Zhevra Runners went "closest, none, closest", and failed while CorpseGlow lit a corpse).
-- The log showed two things about Forever. Nameplates are restricted regions: asking one where it is on screen
-- (GetCenter) is an error, and that error made every look fail. And within one press, a macro's [conditions] still see
-- the target you had before it: after "/cleartarget", "/target [noexists] X" doesn't act. So the macros no longer chain
-- "/cleartarget" with [noexists] lines; each line's conditions are written about the target you had before the press.
-- 1.4.3 (the user: "now it doesnt work at all"): Forever refuses "/target nameplate1" in a macro (the game ran it on
-- every press, the target stayed none; before, the by-name line behind it had hidden that). So a unit is targeted by
-- name (the game takes the closest of that name) or by the game's own Tab, never by its nameplate.
-- Distance: the game gives addons no distance to other units, only "in range" checks, so "closest" is the nearest of
-- these bands: Pick Pocket's range (5 yd), Sap's range, 10 yd (duel), 11 yd (trade), 28 yd (follow), further. Within a
-- band, the unit whose nameplate is lower on the screen (usually nearer the camera) comes first.

local VERSION = "1.5.11"
local PICK_POCKET, SAP = 921, 6770
local MELEE = 1752                                        -- Sinister Strike: melee range, and it takes players
local SAP_IDS = { [6770] = true, [2070] = true, [11297] = true }        -- Sap, every rank
local HUMANOID = 7                                                       -- creature type id
local CYCLE = 8                       -- seconds: TK Find going round the list's names keeps going within this
local AGAIN = 10                      -- seconds: TK Pickpocket pressed again on its last unit finishes the job
local KEEP_PICKED = 2 * 3600          -- a robbed unit is skipped for 2 hours (a respawn is a new unit anyway)
local MAX_BODY = 255                  -- a macro's text: the game takes up to 255 characters
local EDIT_GAP = 0.4                  -- seconds: a macro is rewritten at most this often while nothing is pressed

local db
local debug = false
local function tell(...) print("|cff9ad0ffTargetKit|r", ...) end
-- What the addon notices by itself (a press that found nobody, a warning, an error, the macros made) goes to the log
-- only, and to chat as well just if you turn chat messages on with /tkit chat (1.4.1, the user: "chat debug menus
-- should be hidden, I don't want to see them"). Answers to what you type in chat (/tkit list, /tkit log, /tkit add
-- ...) still show there; what you do in the window shows on the window's bottom line.
local function note(...) if db and db.chat then tell(...) end end

-- The log (1.2.0, the user: "logging should be explicit so we can catch issues"). Always on, not only with
-- /tkit debug. Every press: which macro, what it saw and why it chose what it did, and the macro it ran. Then what came
-- of it in the next 2 s: the game's error line, the cast, the new target. Also the game's settings at login, macros
-- and keys made (and checked), anything the game blocked, and every error with where. Kept in TargetKitDB.log (the
-- last 2000 lines; 400 until 1.5.4, when a battleground's Sap presses pushed the user's Pick Pocket test out); WoW writes it on /reload or logout, where Claude can read it. /tkit log shows the last lines.
local LOG_MAX = 2000
local early = {}
local function clean(v)
  return (tostring(v):gsub("|c%x%x%x%x%x%x%x%x", ""):gsub("|r", ""):gsub("|H.-|h(.-)|h", "%1"):gsub("\n", " / "))
end
local function store(line)
  if not db then early[#early + 1] = line return end
  if type(db.log) ~= "table" then db.log = {} end
  db.log[#db.log + 1] = line
  while #db.log > LOG_MAX do table.remove(db.log, 1) end
end
local function log(kind, ...)
  local parts = {}
  for i = 1, select("#", ...) do parts[#parts + 1] = clean(select(i, ...)) end
  store((date and date("%m-%d %H:%M:%S") or "") .. string.format(" [%.1f] ", GetTime()) .. kind .. ": "
    .. table.concat(parts, " "))
end
local function say(...)                          -- to the log always, to chat with /tkit debug
  log("debug", ...)
  if debug then tell(...) end
end

local function cvar(name)
  local ok, v = pcall(GetCVar, name)
  return ok and tostring(v) or "?"
end

-- What the game ran for a press (1.2.1, the user: "added a target in the find list but macro does not work when
-- pressing"; the log showed each press and its macro, but not whether the game ran it). The game's own targeting and
-- casting functions are watched with hooksecurefunc, which only looks after the fact and can't get in the macro's way.
-- Every call is noted with its time; a press's last line (the marker, see onPress) picks up the ones of that moment,
-- and 0.3 s later they are logged with where the target went.
local recent = {}                                -- { t = GetTime(), s = "TargetUnit(nameplate3)" }, the last 20
local function noteRan(fname, ...)
  local args = {}
  for i = 1, select("#", ...) do args[#args + 1] = tostring((select(i, ...))) end
  recent[#recent + 1] = { t = GetTime(), s = fname .. "(" .. table.concat(args, ", ") .. ")" }
  if #recent > 20 then table.remove(recent, 1) end
end
if hooksecurefunc then
  for _, fname in ipairs({ "TargetUnit", "ClearTarget", "TargetNearestEnemy", "TargetNearestEnemyPlayer",
                           "TargetNearestFriend", "TargetLastTarget", "CastSpellByName", "CastSpellByID" }) do
    if type(_G[fname]) == "function" then
      hooksecurefunc(fname, function(...) noteRan(fname, ...) end)
    end
  end
end

-- Run a handler; an error is logged with where (and the Lua stack when the game gives it) and said once in chat,
-- never swallowed. The same error again is logged its first 3 times, then every 50th.
local failed = {}
local function try(where, fn, ...)
  local n, args = select("#", ...), { ... }
  local ok, err = xpcall(function() return fn(unpack(args, 1, n)) end, function(e)
    return tostring(e) .. (debugstack and (" @ " .. debugstack(2, 3, 0)) or "")
  end)
  if not ok then
    failed[where] = (failed[where] or 0) + 1
    local count = failed[where]
    if count <= 3 or count % 50 == 0 then
      log("ERROR", where .. (count > 1 and (" (" .. count .. " times so far)") or "") .. ":", err)
    end
    if count == 1 then
      note("|cffff6060an error in " .. where .. "|r (" .. clean(err):sub(1, 120) .. "). It's in the log: /tkit log"
        .. " shows it, /reload saves it for a closer look.")
    end
  end
  return ok
end

local function spellName(id)
  local n = (C_Spell and C_Spell.GetSpellName and C_Spell.GetSpellName(id)) or (GetSpellInfo and GetSpellInfo(id))
  return n
end
local function PP() return spellName(PICK_POCKET) or "Pick Pocket" end
local function SAPN() return spellName(SAP) or "Sap" end

-- 1.4.8 (the user, in a battleground: "sap macro does not work, after targeting the first enemy, pressing the button
-- again does not switch to closer targets"; the log: "attempted to index a table that cannot be indexed with secret
-- keys", 300 times). There the game hides some values about units from addons ("secret" values). TargetKit treats a
-- hidden value as unknown: it never compares one or uses it as a key, and a unit whose id is hidden isn't seen.
local isSecret = issecretvalue or function() return false end
local function known(v) return v ~= nil and not isSecret(v) end
local function yes(fn, ...)                              -- a yes/no from the game: nil when hidden or refused
  local ok, v = pcall(fn, ...)
  if not ok or (v ~= nil and isSecret(v)) then return nil end
  if v then return true end
  return false
end
local hidden = false                                     -- a look met units the game hides (said once in the log)
local function nameOf(u)                                 -- a unit's name, nil when hidden or refused
  local ok, n = pcall(UnitName, u)
  if ok and known(n) then return n end
end
-- A unit's name for the log (1.5.10). Where the game hides mobs' names from addons (Blackrock Depths, Alterac Valley)
-- the log wrote such a unit as "none" until 1.5.9, as if there were no target: the user's 189 TK Pickpocket presses in
-- Blackrock Depths read "target none -> none" while Pick Pocket went off 177 times. nobody: what to say when there is
-- no unit at all.
local HIDDEN_UNIT = "a unit the game hides"
local function shown(u, nobody)
  local n = nameOf(u)
  if n then return n end
  if yes(UnitExists, u) then return HIDDEN_UNIT end
  return nobody
end
-- A player's whole name. On Forever players have a first and a last name ("FirstName LastName", the user, 1.5.2), and
-- the game hands the last name to addons in the field other versions use for the realm: UnitName gives "Rayna", "Duskmere"
-- for Rayna Duskmere. Until 1.5.2 TargetKit joined them as "Rayna-Duskmere", which is nobody's name.
local function fullName(u)
  local ok, n, last = pcall(UnitName, u)
  if not ok or not known(n) then return nil end
  if known(last) and last ~= "" then n = n .. " " .. last end
  return n
end

-- ---------- what the addon can see about a unit ----------
local function inRange(id, unit)
  local name = spellName(id)
  local check = (C_Spell and C_Spell.IsSpellInRange) or IsSpellInRange
  if not (name and check) then return false end
  local ok, r = pcall(check, name, unit)
  if not ok or r == nil or isSecret(r) then return nil end               -- unknown, or no answer (Pick Pocket on a player)
  return r == true or r == 1
end

local function interact(unit, index)
  if not CheckInteractDistance then return false end
  local ok, r = pcall(CheckInteractDistance, unit, index)
  if not ok or (r ~= nil and isSecret(r)) then return nil end            -- unknown
  return r and true or false
end

-- 1 Pick Pocket's or melee range (about 5 yd), 2 Sap's, 3 duel (10 yd), 4 trade (11 yd), 5 follow (28 yd), 6 further;
-- nil: the game said nothing (all hidden or refused). Pick Pocket only takes NPCs, so for a player the game gives no
-- answer to it, and melee range is asked with Sinister Strike instead (1.5.0, the user: yes to "a player within about
-- 5 yards would come before one at the edge of Sap range"). Each question is asked only if the closer ones said no.
local function reach(unit)
  local a = inRange(PICK_POCKET, unit)
  if a == nil then a = inRange(MELEE, unit) end
  if a then return 1 end
  local b = inRange(SAP, unit)
  if b then return 2 end
  local c = interact(unit, 3)
  if c then return 3 end
  local d = interact(unit, 2)
  if d then return 4 end
  local e = interact(unit, 4)
  if e then return 5 end
  if a == nil and b == nil and c == nil and d == nil and e == nil then return nil end
  return 6
end

local function isHumanoid(unit)                          -- nil when the game hides it
  local ok, name, id = pcall(UnitCreatureType, unit)
  if not ok then return nil end
  if known(id) and type(id) == "number" then return id == HUMANOID end
  if not known(name) then return nil end
  local info = C_CreatureInfo and C_CreatureInfo.GetCreatureTypeInfo and C_CreatureInfo.GetCreatureTypeInfo(HUMANOID)
  return name == ((info and info.name) or "Humanoid")
end

local function hasSap(unit)
  for i = 1, 40 do
    local id
    if C_UnitAuras and C_UnitAuras.GetDebuffDataByIndex then
      local ok, d = pcall(C_UnitAuras.GetDebuffDataByIndex, unit, i)
      if not ok or not known(d) then return false end                 -- none, or hidden: not known to be sapped
      id = d.spellId
      if not known(id) then return false end
    elseif UnitDebuff then
      local name, _, _, _, _, _, _, _, _, spellId = UnitDebuff(unit, i)
      if not name then return false end
      id = spellId
    else
      return false
    end
    if SAP_IDS[id] then return true end
  end
  return false
end

local function dead(unit) return yes(UnitIsDeadOrGhost or UnitIsDead, unit) or false end

-- In a battleground or an arena (1.5.5): there TK Sap's lines put enemy players first, to catch fading rogues;
-- anywhere else the game's nearest enemy, mobs too (the user: "sap should also work on mobs too").
local function inPvP()
  local ok, inside, kind = pcall(IsInInstance)
  return ok and inside and (kind == "pvp" or kind == "arena") and true or false
end

-- 1.5.3 (the user: "ideally fading rogues should be highest priority out of all rules of targeting"): a unit with a
-- stealth effect on it, found by spell id (Classic's: Stealth, Vanish, Prowl, Shadowmeld) or by that spell's name in
-- your client's language. Hidden or unreadable auras mean no.
local STEALTH_IDS = { [1784] = true, [1785] = true, [1786] = true, [1787] = true, [1856] = true, [1857] = true,
                      [11327] = true, [11329] = true, [5215] = true, [6783] = true, [9913] = true, [20580] = true }
local stealthNames
local function hasStealth(unit)
  if not stealthNames then
    stealthNames = {}
    for id in pairs(STEALTH_IDS) do local n = spellName(id); if n then stealthNames[n] = true end end
  end
  for i = 1, 40 do
    local id, name
    if C_UnitAuras and C_UnitAuras.GetBuffDataByIndex then
      local ok, d = pcall(C_UnitAuras.GetBuffDataByIndex, unit, i)
      if not ok or not known(d) then return false end
      id, name = d.spellId, d.name
    elseif UnitBuff then
      local ok, n, _, _, _, _, _, _, _, sid = pcall(UnitBuff, unit, i)
      if not ok or not known(n) then return false end
      id, name = sid, n
    else
      return false
    end
    if (known(id) and STEALTH_IDS[id]) or (known(name) and stealthNames[name]) then return true end
  end
  return false
end

-- every unit the addon can see, once each: nameplates first (their tokens are the steadiest for the click), then
-- mouseover, soft targets, target, focus and your group
local TOKENS = { "mouseover", "softenemy", "softinteract", "softfriend", "target", "focus" }
local rememberName                                       -- set below (TK Find)
local function visibleUnits()
  local out, seen = {}, {}
  out.unseen = 0                                         -- units in sight whose id and name the game hides (1.5.10)
  local function add(u)
    if not yes(UnitExists, u) or yes(UnitIsUnit, u, "player") ~= false then return end
    local ok, g = pcall(UnitGUID, u)
    local masked = false
    if not ok or not known(g) then                       -- hidden by the game (battlegrounds): its name stands in
      local n = fullName(u)
      if not hidden then
        hidden = true
        log("addon", "the game hides some units' ids from addons here (" .. u .. "), so TargetKit knows them by name"
          .. (n and "" or " (this one's name is hidden too, so it isn't seen)"))
      end
      if not n then
        if u:match("^nameplate%d+$") then out.unseen = out.unseen + 1 end    -- counted once: by its nameplate
        return
      end
      g, masked = "name:" .. n, true
    end
    if not seen[g] then
      seen[g] = true
      out[#out + 1] = { unit = u, guid = g, masked = masked }
      if rememberName then rememberName(u) end
    end
  end
  if C_NamePlate and C_NamePlate.GetNamePlates then
    for _, plate in ipairs(C_NamePlate.GetNamePlates() or {}) do
      local u = plate.namePlateUnitToken or (plate.UnitFrame and plate.UnitFrame.unit)
      if u then add(u) end
    end
  end
  for _, u in ipairs(TOKENS) do add(u) end
  local raid = IsInRaid and IsInRaid()
  for i = 1, raid and 40 or 4 do add((raid and "raid" or "party") .. i) end
  return out
end

-- Nearest band first; within a band, the nameplate lower on the screen first where the game lets an addon measure it.
-- On Forever it doesn't (1.4.2: "Can't measure restricted regions"), so after the first refusal ties go by a steady
-- order (the unit's id), which still lets TK Find go round them one by one.
local measure = true
local function plateY(unit)
  if not measure then return nil end
  local plate = C_NamePlate and C_NamePlate.GetNamePlateForUnit and C_NamePlate.GetNamePlateForUnit(unit)
  if not (plate and plate.GetCenter) then return nil end
  local ok, _, y = pcall(plate.GetCenter, plate)
  if ok then return y end
  measure = false
  log("addon", "the game doesn't let addons measure nameplates here (" .. clean(_):sub(1, 90) .. "), so units in the"
    .. " same range band are taken in a steady order instead of lowest on screen first")
  return nil
end

local function rank(list)
  for _, c in ipairs(list) do
    if not c.reach then
      c.reach = reach(c.unit) or 6
      c.y = plateY(c.unit) or math.huge
    end
  end
  table.sort(list, function(a, b)
    if a.reach ~= b.reach then return a.reach < b.reach end
    if a.y ~= b.y then return a.y < b.y end
    return a.guid < b.guid
  end)
  return list
end

local BAND = { "melee range", "Sap range", "10 yd", "11 yd", "28 yd", "further" }
local function describe(c) return (nameOf(c.unit) or "?") .. " (" .. c.unit .. ", " .. BAND[c.reach] .. ")" end

local function passed(c, why) return (nameOf(c.unit) or "?") .. " (" .. c.unit .. "): " .. why end

-- The line that targets a unit the addon chose. Your target or focus, or someone in your group, by token. Anything else
-- by name, exactly: the mouseover and the soft targets follow the mouse and camera (1.4.0), and Forever refuses a
-- nameplate's token in a macro (1.4.3). The game takes the closest unit of that name.
local function steady(u)
  return u == "target" or u == "focus" or u:match("^party%d$") or u:match("^raid%d+$")
end
-- 1.5.2 (the user: "in forever players have "FirstName LastName" format, so /target might be better even if looser,
-- right? /targetexact FirstName fails because LastName is missing, correct?"). A player with a last name gets two lines:
-- the looser "/target FirstName" first (it takes the closest whose name starts so; left out when another unit in sight
-- shares the first name), then "/targetexact FirstName LastName" last. The last line that finds someone wins, so the
-- exact one wins whenever the game takes it. /targetexact takes the whole name only, so "La" never finds "Laura".
local function targetLine(c, cond, units)
  local pre = cond and (cond .. " ") or ""
  if steady(c.unit) then return "/target " .. pre .. c.unit end
  local ok, n, last = pcall(UnitName, c.unit)
  if not ok or not known(n) then return "/target " .. pre .. c.unit end
  if not known(last) or last == "" then return "/targetexact " .. pre .. n end
  local exact = "/targetexact " .. pre .. n .. " " .. last
  for _, o in ipairs(units or {}) do
    if o.guid ~= c.guid and nameOf(o.unit) == n then return exact end      -- another of that first name: exact only
  end
  return "/target " .. pre .. n .. "\n" .. exact
end
local function seen(lists, rejected, others)    -- what a look saw, for the log of the press that uses it
  local out = {}
  for _, list in ipairs(lists) do for _, c in ipairs(list) do out[#out + 1] = describe(c) end end
  for _, r in ipairs(rejected) do out[#out + 1] = r end
  while #out > 12 do table.remove(out) end
  if others and others > 0 then out[#out + 1] = others .. " others not on the find list" end
  return out
end

-- ---------- TK Sap ----------
-- The targeting lines' conditions are about the target you had before the press (that's what the game checks), and the
-- last line that finds someone wins: no attackable target, the game's nearest enemy; then, unless you already have a
-- living enemy player, the game's nearest enemy player (revealed stealthers too), which wins if there is one.
-- The fixed macro (in combat, or when a look fails) starts from scratch every press (1.4.8): it can't know whether
-- your target is near, and the user wants "the closest physically possible".
local function sapFixed()
  local sap = SAPN()
  return table.concat({
    "/cast [@mouseover,harm,nodead] " .. sap,
    "/stopmacro [@mouseover,harm,nodead]",
    "/cleartarget",
    inPvP() and "/targetenemyplayer" or "/targetenemy",
    "/cast " .. sap }, "\n")
end

-- 1.4.9: the game may hide any of these (battlegrounds). Unknown isn't a no: for a unit whose id is hidden (an enemy,
-- friends' ids read normally) it's taken as attackable; whether it's fighting, or humanoid, unknown means try it.
local function sapWhyNot(u, masked)
  local attack = yes(UnitCanAttack, "player", u)
  if attack == false or (attack == nil and not masked) then return "can't be attacked" end
  if dead(u) then return "dead" end
  if yes(UnitAffectingCombat, u) then return "in combat (Sap needs it out of combat)" end
  if isHumanoid(u) == false then return "not humanoid (Sap takes humanoids)" end
  if hasSap(u) then return "sapped already" end
end

local function sapBuild(units)
  local sap = SAPN()
  local players, npcs, rejected = {}, {}, {}
  for _, c in ipairs(units or visibleUnits()) do
    local u = c.unit
    local okWhy, why = pcall(sapWhyNot, u, c.masked)
    if not okWhy then why = "the game hides it here" end
    local isPlayer = yes(UnitIsPlayer, u)
    if why then
      rejected[#rejected + 1] = passed(c, why)
    elseif isPlayer or (isPlayer == nil and c.masked) then
      players[#players + 1] = c
    else
      npcs[#npcs + 1] = c
    end
  end
  rank(players)
  rank(npcs)
  local sneak                                            -- the closest stealthed enemy player TargetKit sees
  for _, c in ipairs(players) do
    if not sneak and hasStealth(c.unit) then sneak = c end
  end
  local saw = seen({ players, npcs }, rejected)
  local head = { "/cast [@mouseover,harm,nodead] " .. sap, "/stopmacro [@mouseover,harm,nodead]" }
  -- When the choice isn't your target already, the macro first clears and asks for the game's nearest enemy player,
  -- then names the choice: the last line that finds someone wins, so the name wins when the game takes it and the
  -- game's pick stands when it doesn't.
  local function isTarget(c) return c.unit == "target" or yes(UnitIsUnit, c.unit, "target") == true end
  local function named(c)
    if isTarget(c) then return end                       -- already it: just Sap
    head[#head + 1] = "/cleartarget"
    head[#head + 1] = "/targetenemyplayer"
    head[#head + 1] = targetLine(c, nil, units)
  end
  -- 1. A stealthed enemy player TargetKit sees, within 28 yd: first of all (1.5.3), and kept once he's your target.
  if sneak and sneak.reach <= 5 then
    named(sneak)
    head[#head + 1] = "/cast " .. sap
    return table.concat(head, "\n"), "a stealthed enemy player, first of all: " .. describe(sneak)
      .. (isTarget(sneak) and " (your target: kept)" or ""), nameOf(sneak.unit), saw
  end
  -- 2. The closest enemy player in Sap range. For players the game never said yes to Sap's range in the user's Arathi
  -- Basin log (most are in combat there), so the 10 yd band counts (Sap's range is about 10 yd, Classic's).
  local p = players[1]
  if p and p.reach <= 3 then
    named(p)
    head[#head + 1] = "/cast " .. sap
    return table.concat(head, "\n"), "enemy player in Sap range: " .. describe(p), nameOf(p.unit), saw
  end
  -- 3. Your target, when TargetKit knows it's in Sap range, attackable and alive; an NPC there gives way to an enemy
  -- player the game finds.
  local n = npcs[1]
  if n and n.reach > 2 then n = nil end
  local tname = nameOf("target")
  local r = yes(UnitExists, "target") and reach("target")
  local tplayer = yes(UnitIsPlayer, "target")
  if r and r <= (tplayer and 3 or 2) and yes(UnitCanAttack, "player", "target")
      and yes(UnitIsDeadOrGhost, "target") == false then
    local pvp = inPvP()
    if not tplayer and pvp then head[#head + 1] = "/targetenemyplayer" end
    head[#head + 1] = "/cast " .. sap
    return table.concat(head, "\n"), "no enemy player in Sap range in sight; your target " .. shown("target", "?")
      .. " is in Sap range, so it stays" .. ((tplayer or not pvp) and "" or " (unless the game finds an enemy player)"),
      nil, saw
  end
  -- 4. Else the NPC in Sap range, or nothing, then the game's nearest enemy player, which wins if it finds one. This is
  -- what caught a rogue fading in that TargetKit couldn't see yet (the user's log); so a player seen further off than
  -- Sap's range is no longer named instead (1.5.1 did that, 1.5.3 took it out).
  -- 1.5.5: outside battlegrounds and arenas, with no enemy player in sight, mobs count: the NPC in Sap range alone,
  -- else the game's nearest enemy of any kind.
  local players_first = inPvP() or #players > 0
  head[#head + 1] = n and targetLine(n, nil, units) or "/cleartarget"
  if players_first then head[#head + 1] = "/targetenemyplayer"
  elseif not n then head[#head + 1] = "/targetenemy" end
  head[#head + 1] = "/cast " .. sap
  local why = not yes(UnitExists, "target") and "no target" or (r == nil and ("your target " .. shown("target", "?")
    .. " can't be measured here") or ("your target " .. shown("target", "?") .. " is out of Sap range"))
  if n and not players_first then
    return table.concat(head, "\n"), "no enemy player in sight; the closest NPC in Sap range: " .. describe(n), nil, saw
  end
  return table.concat(head, "\n"), "no enemy player in Sap range in sight; " .. why .. ", so the game's nearest enemy"
    .. (players_first and " player" or "") .. " from scratch" .. (n and (", else " .. describe(n)) or ""), nil, saw
end

-- ---------- TK Pickpocket ----------
local last = { find = { t = 0 }, pick = { guid = nil, t = 0 } }

local function picked(guid)
  local t = db.picked[guid]
  return t and time() - t < KEEP_PICKED
end

-- 1.5.5 (the user: yes to "Add a mouseover option to TK Pickpocket, so hovering an NPC and pressing robs that one"; in
-- Alterac Valley the game hid the NPCs from TargetKit): just before its casts every TK Pickpocket macro targets your
-- mouseover enemy, if there is one. It comes after the other targeting lines, so it wins.
local PICK_MOUSE = "/target [@mouseover,harm,nodead] mouseover"
local function withMouse(text)
  if not text then return nil end
  local out, done = {}, false
  for line in text:gmatch("[^\n]+") do
    if not done and line:find("^/cast") then out[#out + 1] = PICK_MOUSE done = true end
    out[#out + 1] = line
  end
  if not done then out[#out + 1] = PICK_MOUSE end
  return table.concat(out, "\n")
end

local function pickFixed()
  return withMouse(table.concat({ "/targetenemy [noharm][dead]", "/cast " .. SAPN(), "/cast " .. PP() }, "\n"))
end

local function pickWhyNot(c)
  local u = c.unit
  if UnitIsPlayer(u) then return "a player (players have no pockets to pick)" end
  if not UnitCanAttack("player", u) then return "can't be attacked" end
  if dead(u) then return "dead" end
  if UnitAffectingCombat(u) then return "in combat" end
  if not isHumanoid(u) then return "not humanoid" end
  if picked(c.guid) then return "robbed already" end
end

-- 1.4.7 (the user: "when stealthed and going past multiple enemies, if I press the button I instantly want to sap and
-- pickpocket the one next to me, I don't want to see a failure due to the old target still being selected even
-- though I'm already gone and going away from it"): the half-done rule only holds while the unit is in range for the
-- missing half; with nobody to rob in sight, a target out of Sap range is let go of; and the macro is rewritten at
-- once when its choice changes (see prepare).
local pickChoose
local function pickBuild(units)
  local text, why, expect, saw, extra = pickChoose(units)
  return withMouse(text), why, expect, saw, extra
end
pickChoose = function(units)
  -- its last unit, half done (Sap or Pick Pocket still on cooldown then): the missing half, while in range for it
  local t = UnitGUID("target")
  if not known(t) then t = nil end                       -- hidden by the game: unknown
  if t and t == last.pick.guid and GetTime() - last.pick.t <= AGAIN and not dead("target")
      and not UnitAffectingCombat("target") then
    local sapped, robbed = hasSap("target"), picked(t)
    local r = reach("target") or 6
    if sapped and not robbed and r <= 1 then
      return "/cast " .. PP(), "Pick Pocket the one just sapped: " .. (nameOf("target") or "?"), nameOf("target"), {}
    elseif robbed and not sapped and r <= 2 then
      return "/cast " .. SAPN(), "Sap the one just robbed: " .. (nameOf("target") or "?"), nameOf("target"), {}
    end
  end
  local list, rejected, refused = {}, {}, {}
  for _, c in ipairs(units or visibleUnits()) do
    local okWhy, why = pcall(pickWhyNot, c)
    if not okWhy then why = "the game hides it here" end
    if why then
      rejected[#rejected + 1] = passed(c, why)
      refused[#refused + 1] = c
    else
      list[#list + 1] = c
    end
  end
  rank(list)
  local saw = seen({ list }, rejected)
  -- By name the game takes the closest unit of that name, so a robbed (or dead, or fighting) one of the same name as
  -- near or nearer gets it instead (a camp of Defias Thugs: the one you just robbed). Then another name in Sap range,
  -- else the game's Tab to the next enemy in front of you (1.4.7).
  local function blocker(c)
    local n = nameOf(c.unit)
    for _, o in ipairs(refused) do
      if nameOf(o.unit) == n then
        o.reach = o.reach or reach(o.unit) or 6
        if o.reach <= c.reach then return o end
      end
    end
  end
  local tg = UnitGUID("target")                          -- your target, robbable and in Sap range: that one
  if not known(tg) then tg = nil end
  for _, o in ipairs(list) do
    if tg and o.guid == tg and o.reach <= 2 then
      local cast = {}
      if not hasSap(o.unit) then cast[#cast + 1] = "/cast " .. SAPN() end
      cast[#cast + 1] = "/cast " .. PP()
      return table.concat(cast, "\n"), "your target, in Sap range, to rob: " .. describe(o), nameOf(o.unit), saw
    end
  end
  local c = list[1]
  local b = c and blocker(c)
  if b then
    local free
    for _, o in ipairs(list) do
      if o.reach <= 2 and not blocker(o) then free = o break end
    end
    if free then
      c = free
    else
      return "/targetenemy\n/cast " .. SAPN() .. "\n/cast " .. PP(), "closest to rob: " .. describe(c) .. ", but a"
        .. " nearer one of that name can't be robbed (" .. passed(b, pickWhyNot(b) or "?") .. ") and would be taken by"
        .. " name, so the game's Tab to the next enemy", nil, saw
    end
  end
  if not c then
    -- 1.5.10: where the game hides the mobs (Blackrock Depths), say so; the game's own targeting does the work there
    local nobody = "no humanoid to rob in sight"
    local unseen = units and units.unseen or 0
    if unseen > 0 then
      nobody = nobody .. " (the game hides " .. unseen .. (unseen == 1 and " unit" or " units") .. " here from addons,"
        .. " so the game's own targeting picks)"
    end
    if yes(UnitExists, "target") and yes(UnitCanAttack, "player", "target") and not dead("target") then
      -- a target out of Sap range, or one whose distance the game hides, is let go of (in the user's Blackrock Depths
      -- log those presses robbed 51 times of 55 and never met a mob robbed already)
      local r = reach("target")
      if (r or 6) > 2 then
        local who = shown("target", "?")
        return "/cleartarget\n/targetenemy\n/cast " .. SAPN() .. "\n/cast " .. PP(), nobody .. ", and "
          .. (r and ("your target " .. who .. " is out of Sap range") or ("the game hides how far your target (" .. who
          .. ") is")) .. ": the game's nearest enemy instead", nil, saw
      end
    end
    return nil, nobody, nil, saw
  end
  local lines = { targetLine(c) }
  if not hasSap(c.unit) then lines[#lines + 1] = "/cast " .. SAPN() end
  lines[#lines + 1] = "/cast " .. PP()
  return table.concat(lines, "\n"), "closest to rob: " .. describe(c), nameOf(c.unit), saw
end

-- ---------- TK Find ----------
local function wanted(unit)
  local name = nameOf(unit)
  if not name then return false end
  name = strlower(name)
  for _, w in ipairs(db.find) do
    if name:find(strlower(w), 1, true) then return true end
  end
  return false
end

local function findWhyNot(unit)
  if not wanted(unit) then return "not on the find list" end
  if not dead(unit) or UnitIsPlayer(unit) then return nil end     -- dead players count
  local r = UnitReaction(unit, "player")
  if r ~= nil and r >= 5 then return nil end                      -- a dead friendly NPC counts
  return "dead, and neutral or hostile, so it could be a mob"
end

-- Full names seen this session (your target, mouseover, nameplates), 1.2.2. The user put "Game" on the list for a unit
-- named "Game something": the addon matches part of a name itself, but its fallback is the game's own /target by
-- name, and whether that takes part of a name isn't checked on Forever. So the fallback also targets, by full name,
-- every unit seen whose name contains a list entry.
local seenNames, seenCount = {}, 0                       -- lower-case name -> the name
rememberName = function(unit)
  local ok, n = pcall(UnitName, unit)
  if not ok or not known(n) or n == "" or n == UNKNOWNOBJECT then return end
  local key = strlower(n)
  if seenNames[key] then return end
  if seenCount >= 500 then seenNames, seenCount = {}, 0 end
  seenNames[key] = n
  seenCount = seenCount + 1
end

local function namesFor(w)                               -- full names seen that contain w, then w itself
  local out, lw = {}, strlower(w)
  for key, n in pairs(seenNames) do
    if key ~= lw and key:find(lw, 1, true) then out[#out + 1] = n end
  end
  table.sort(out)
  out[#out + 1] = w
  return out
end

-- By name: reaches units with no nameplate (far, friendly with friendly nameplates off). "/cleartarget", then a plain
-- "/target name" for each name: a name nobody near has changes nothing, the last one found wins, so the list goes in
-- backwards (your first entry wins). The game takes the closest unit of a name, alive or a corpse; it can't skip
-- corpses here (a condition would see the target you had before the press).
local function findFixed(n)
  n = n or MAX_BODY
  local names = {}
  for _, w in ipairs(db.find) do
    for _, name in ipairs(namesFor(w)) do names[#names + 1] = name end
  end
  local lines, size = { "/cleartarget" }, #"/cleartarget"
  local kept = {}
  for _, name in ipairs(names) do                        -- as many as fit, first entries first
    local line = "/target " .. name
    if size + 1 + #line > n then break end
    kept[#kept + 1] = line
    size = size + 1 + #line
  end
  for i = #kept, 1, -1 do lines[#lines + 1] = kept[i] end
  return table.concat(lines, "\n")
end

-- 1.5.11 (the user: "i am looking for black slayers but when spamming the find macro I get other targets as well, like
-- Felbeasts"). 1.5.9 Tabbed whenever the name landed on a corpse, and the game's Tab takes the nearest living enemy, on
-- the list or not: the log had "target now none", "Black Slayer" (the corpse), "Felbeast" on press after press. So Tab
-- is only written where it can't land off the list: TargetKit sees a living enemy on the list, every other living enemy
-- it sees is on the list too, the game hides none of them, and enemy nameplates are on (Tab goes through the enemies
-- whose nameplates show; with them off TargetKit can't see what Tab would reach). Otherwise a corpse is let go of.
local function tabPast(units)
  if cvar("nameplateShowEnemies") ~= "1" then return false, "enemy nameplates are off" end
  if (units.unseen or 0) > 0 then return false, "the game hides " .. units.unseen .. " near you" end
  local mine = false
  for _, c in ipairs(units) do
    if yes(UnitCanAttack, "player", c.unit) ~= false and not dead(c.unit) then        -- unknown counts as an enemy
      local okW, w = pcall(wanted, c.unit)
      if not (okW and w) then return false, (nameOf(c.unit) or HIDDEN_UNIT) .. " is near and not on your list" end
      mine = true
    end
  end
  if not mine then return false, "no living enemy on your list in sight" end
  return true
end

local function findBuild(units)
  if #db.find == 0 then return "", "empty list", nil, {} end
  units = units or visibleUnits()
  local list, rejected, others = {}, {}, 0
  for _, c in ipairs(units) do
    local okWhy, why = pcall(findWhyNot, c.unit)
    if not okWhy then why = "the game hides it here" end
    if not why then
      list[#list + 1] = c
    elseif why == "not on the find list" then
      others = others + 1
    else
      rejected[#rejected + 1] = passed(c, why)
    end
  end
  rank(list)
  local saw = seen({ list }, rejected, others)
  -- Forever refuses "/target nameplateN" in a macro (1.4.3), so a unit can only be targeted by name (the closest of
  -- that name, in any direction) or by the game's Tab. Tab goes through every enemy in front of you whose nameplate
  -- shows, so it landed on other mobs; 1.4.5 drops it (the user: "it's now working but is inconsistent, and seems
  -- it's still targeting other mobs other than the ones selected, if it's too messy let's just drop cycling"). So
  -- TK Find only ever targets by name, so only what's on your list: the closest match; with one of them targeted,
  -- the next name from the list in sight (each once a round, then round again). Mobs sharing a name: the closest.
  if #list == 0 then
    return nil, "none in sight, so by name (with the full names seen that contain a list entry); a corpse is let go of",
      nil, saw
  end
  local tab, tabWhy = tabPast(units)
  local past = tab and "; past a corpse, the game's Tab (only your list in sight)"
    or ("; a corpse is let go of, no Tab (" .. tabWhy .. ")")
  local fresh = GetTime() - last.find.t > CYCLE                       -- a pause: a new round
  local done = fresh and {} or (last.find.names or {})
  local tname = nameOf("target")
  if UnitExists("target") and not findWhyNot("target") then
    local other, again
    for _, c in ipairs(list) do                                       -- closest first
      local n = nameOf(c.unit)
      if n ~= tname then
        if not done[n] and not other then other = c end
        if not again then again = c end
      end
    end
    if other then
      local n = nameOf(other.unit)
      return targetLine(other), "your target " .. shown("target", "?") .. " is on the list; the next name, by name: "
        .. describe(other) .. past, n, saw, { name = n, from = tname, tab = tab }
    end
    if again then
      local n = nameOf(again.unit)
      return targetLine(again), "your target " .. shown("target", "?") .. " is on the list; every name had, so round again"
        .. " by name: " .. describe(again) .. past, n, saw, { name = n, from = tname, reset = true, tab = tab }
    end
  end
  local pick = list[1]
  local n = nameOf(pick.unit)
  return targetLine(pick), "the closest on the list: " .. describe(pick) .. " (" .. #list .. " in sight)" .. past, n,
    saw, { name = n, tab = tab }
end

-- ---------- the macros ----------
local BUTTONS = {             -- name: the marker button (TKFindMark) and the key in TargetKitDB.keys
  { name = "TKFind", macro = "TK Find", icon = "INV_Misc_Spyglass_02", build = findBuild, fixed = findFixed },
  { name = "TKPick", macro = "TK Pickpocket", icon = "INV_Misc_QuestionMark", show = PICK_POCKET,
    build = pickBuild, fixed = pickFixed },
  { name = "TKSap", macro = "TK Sap", icon = "INV_Misc_QuestionMark", show = SAP, build = sapBuild, fixed = sapFixed },
}

local watching                                           -- the last press, for 2 s: what came of it goes to the log
local lastCorpse                                         -- { t, name }: the last time a dead, not friendly unit was targeted
local saidNobody, saidMissed, targetBefore = 0, {}, "none"

-- A macro: its tooltip line, the choice, and last a /click on a plain button (the marker). Clicking that runs no
-- addon code, but its Click is watched by hooksecurefunc, so a press shows in the log. It comes last so that nothing
-- of the addon's comes before the targeting (TK Sap's mouseover Sap ends its macro early, so that press isn't logged;
-- its cast is).
local function marker(b) return "/click " .. b.name .. "Mark" end
local function tooltipLine(b)
  local show = b.show and spellName(b.show)
  return show and ("#showtooltip " .. show .. "\n") or ""
end
local function room(b) return MAX_BODY - #tooltipLine(b) - #marker(b) - 1 end

local function fit(text, n)                              -- whole lines, up to n characters
  if #text <= n then return text, false end
  local out = ""
  for line in text:gmatch("[^\n]+") do
    local more = out == "" and line or (out .. "\n" .. line)
    if #more > n then break end
    out = more
  end
  return out, true
end

local function compose(b, text)
  local kept, short = fit(text or "", room(b))
  if short and b.cutSaid ~= text then
    b.cutSaid = text
    log("WARN", b.macro .. ": its macro would be over " .. MAX_BODY .. " characters, so it was cut to: " .. kept)
  end
  return tooltipLine(b) .. (kept ~= "" and (kept .. "\n") or "") .. marker(b), kept
end

-- Into the macro, out of combat only. Unchanged (as the game keeps it): nothing to do. Otherwise at most every
-- EDIT_GAP seconds, and not while the game's Macros window is open (you may be editing there), unless forced: right
-- after a press (the next press must get the next unit), a change to the find list, combat starting.
local function write(b, force, urgent)                   -- urgent: no EDIT_GAP wait (the Macros window still holds it)
  if not b.body or InCombatLockdown() or not (GetMacroIndexByName and EditMacro) then return end
  local i = GetMacroIndexByName(b.macro)
  if not i or i == 0 then
    if not b.missingSaid then
      b.missingSaid = true
      log("WARN", b.macro .. ": not in your macros (deleted?), so it can't be written; /tkit macros makes it again")
    end
    return
  end
  b.missingSaid = nil
  if b.body == b.written and select(3, GetMacroInfo(i)) == b.stored then
    b.live = b.state                                     -- the same text: this look's reasons stand for it
    return
  end
  local now = GetTime()
  if not force then
    if not urgent and now - (b.editedAt or -100) < EDIT_GAP then return end
    if MacroFrame and MacroFrame.IsShown and MacroFrame:IsShown() then return end
  end
  EditMacro(i, b.macro, nil, b.body)
  b.written, b.editedAt, b.live = b.body, now, b.state
  b.stored = select(3, GetMacroInfo(GetMacroIndexByName(b.macro)))
  if not b.firstSaid then                                -- once a session: the game took the edit (or not, below)
    b.firstSaid = true
    log("macros", b.macro .. ": TargetKit writes its choice into it from now on; first: " .. b.body)
  end
  if b.stored ~= b.body and not b.mismatchSaid then
    b.mismatchSaid = true
    log("WARN", b.macro .. ": written as " .. b.body .. ", but the game keeps it as " .. tostring(b.stored))
  end
end

-- TK Find's skull (the user: "make it so target macro adds skull marker too"). 1.5.7 set it from addon code
-- (SetRaidTarget), and Forever forbids that (the log: "the game blocked TargetKit from UNKNOWN()
-- (ADDON_ACTION_FORBIDDEN)" on every press). 1.5.8: a line in TK Find's macro, after its targeting, as the user's
-- RXPGuides targeting macro does ("/tm !7"): "/tm !8" puts the skull (8) on your target, and the "!" means it's only
-- set, never toggled off by a second press. /tkit skull turns it off and on.
local SKULL_LINE = "/tm !8"
-- 1.5.9 (the user: "target macro does not skip dead mobs"): by name the game takes the closest unit of that name, and
-- after a kill that's the corpse (the log: TK Find's by-name lines on every press; TargetKit can't see corpses, they
-- have no nameplate). Friendly dead (players, NPCs) stay: they count, the user's first request. A line's [dead] sees
-- the target a /target line before it set (the 1.5.10 log: the Tab ran with a living target before the press).
-- 1.5.9 Tabbed to the nearest living enemy, which took mobs off the list (Felbeasts, 1.5.11, see tabPast). Now: the
-- Tab only where tabPast says it can't land off the list, then a corpse still targeted is let go of: no target, never
-- one off your list.
local TAB_PAST = "/targetenemy [dead,nohelp]"
local LET_GO = "/cleartarget [dead,nohelp]"
local function skullFor(b) return b.name == "TKFind" and db and db.skull ~= false end
local function tailRoom(b)                               -- room TK Find's last lines take (the by-name macro has no Tab)
  if b.name ~= "TKFind" then return 0 end
  return #LET_GO + 1 + (skullFor(b) and (#SKULL_LINE + 1) or 0)
end
local function withSkull(b, text, tab)                   -- TK Find's last lines: past a corpse, then the skull
  if b.name ~= "TKFind" or not text or text == "" then return text end
  if tab then text = text .. "\n" .. TAB_PAST end
  text = text .. "\n" .. LET_GO
  if skullFor(b) then text = text .. "\n" .. SKULL_LINE end
  return text
end

local function prepare(force)                            -- look once, write all three (out of combat)
  if not db or InCombatLockdown() then return end
  targetBefore = shown("target", "none")
  local okLook, units = pcall(visibleUnits)
  if not okLook then
    try("TargetKit looking", error, units)               -- logged (and counted) like any error
    units = {}
  end
  for _, b in ipairs(BUTTONS) do
    local n = room(b) - tailRoom(b)
    local text, why, expect, saw, extra
    local ok = try(b.macro .. " choosing", function() text, why, expect, saw, extra = b.build(units, n) end)
    if not ok then text, why, expect, saw, extra = nil, "an error (logged), so the fixed macro", nil, {}, nil end
    if not text then why = why or "nothing found, so the fixed macro" end
    local body, kept = compose(b, withSkull(b, text or b.fixed(n), text and extra and extra.tab))
    b.state = { text = kept, why = why, expect = expect, saw = saw or {}, extra = extra or {} }
    b.body = body
    -- TK Sap and TK Pickpocket: a new choice (a player in Sap range, the next one to rob as you walk past) is
    -- written at once, without the 0.4 s wait (1.4.6, 1.4.7)
    local urgent = (b.name == "TKSap" or b.name == "TKPick") and kept ~= (b.live and b.live.text)
    write(b, force, urgent)
  end
end

-- How long the looks take (1.5.0, the user: "wouldnt this be slow to compute or drain performance?"). Each look out of
-- combat is timed (debugprofilestop, in milliseconds) and every 5 minutes the log says how many there were, the
-- average and the longest. A look a new nameplate asks for waits if the last one was under 0.1 s ago.
local perf = { n = 0, total = 0, max = 0, since = nil, lastEvent = -10 }
local function look(force, fromEvent)
  if not db or InCombatLockdown() then return end
  local now = GetTime()
  if fromEvent then                                      -- many nameplates at once: one look per 0.1 s
    if now - perf.lastEvent < 0.1 then return end
    perf.lastEvent = now
  end
  local clock = debugprofilestop
  local t0 = clock and clock()
  prepare(force)
  if not t0 then return end
  local ms = clock() - t0
  perf.n, perf.total = perf.n + 1, perf.total + ms
  if ms > perf.max then perf.max = ms end
  perf.since = perf.since or now
  if now - perf.since >= 300 then
    log("perf", string.format("%d looks in the last %.0f min, %.2f ms each on average, the longest %.2f ms", perf.n,
      (now - perf.since) / 60, perf.total / perf.n, perf.max))
    perf.n, perf.total, perf.max, perf.since = 0, 0, 0, now
  end
end

local function resetMacros()                             -- the fixed macros, just before combat locks them
  if not db or InCombatLockdown() then return end
  for _, b in ipairs(BUTTONS) do
    local body, kept = compose(b, withSkull(b, b.fixed(room(b) - tailRoom(b))))
    b.state = { text = kept, why = "the fixed macro (in combat, or just before)", saw = {} }
    b.body = body
    write(b, true)
  end
end

local function afterPress(p)                             -- 0.3 s after a press: what the game ran, where the target went
  local b, st = p.b, p.st
  if b.name == "TKFind" and yes(UnitIsDeadOrGhost, "target") and yes(UnitCanAssist, "player", "target") == false then
    log("WARN", "TK Find: your target is dead and not friendly (" .. (nameOf("target") or "a hidden name") .. "):"
      .. " the macro's let-go-of-a-corpse line didn't take")
  end
  local after = shown("target", "none")
  log("result", b.macro .. ": the game ran " .. (#p.ran > 0 and table.concat(p.ran, ", ") or "nothing we watch")
    .. "; target " .. p.before .. " -> " .. after)
  if st.expect and nameOf("target") ~= st.expect then
    log("WARN", b.macro .. ": it chose " .. (st.why or "?") .. ", but your target is " .. after
      .. " (the game didn't take the macro's target line)")
    if not saidMissed[b.name] then
      saidMissed[b.name] = true
      note("|cffff6060" .. b.macro .. " chose a target, but the game didn't target it|r (your target: " .. after
        .. "). /reload and tell Claude: the log has the details.")
    end
  end
  if b.name == "TKFind" and after == "none" and p.corpse and GetTime() - saidNobody > 3 then
    saidNobody = GetTime()
    local msg = "TK Find: the closest " .. p.corpse .. " is dead, so it let it go."
      .. ((st.extra or {}).tab and " The game's Tab found no living one in front of you either."
        or " A living one further off can't be reached past it without the game's Tab, which could take other mobs"
          .. " near you: get closer to it and press again.")
    log("result", msg)
    note(msg)
  elseif b.name == "TKFind" and after == "none" and #db.find > 0 and GetTime() - saidNobody > 3 then
    saidNobody = GetTime()
    local msg = "TK Find: nobody on your find list (" .. table.concat(db.find, ", ") .. ") is near enough to target."
      .. " The game's own target-by-name found nobody either."
    log("result", msg)
    note(msg)
  end
  if b.name == "TKPick" and st.expect and nameOf("target") == st.expect then   -- its last unit, for the half-done rule
    last.pick.guid, last.pick.t = UnitGUID("target"), p.at
  end
end

local function onPress(b)                                -- the macro's last line ran: the press is real
  local st = b.live or b.state or { text = "", why = "?", saw = {} }
  local now = GetTime()
  watching = { macro = b.macro, untilT = now + 2 }
  local ran = {}
  for _, r in ipairs(recent) do if now - r.t <= 0.1 then ran[#ran + 1] = r.s end end
  recent = {}
  log("press", b.macro .. ": " .. (st.why or "?") .. " -> " .. st.text)
  if #st.saw > 0 then log("press", "  saw: " .. table.concat(st.saw, "; ")) end
  if debug then tell(b.macro .. ": " .. (st.why or "?") .. "\n" .. st.text) end
  if b.name == "TKFind" then
    if #db.find == 0 then
      local msg = "your find list is empty. /tkit add <name> adds one (part of a name is enough), or target"
        .. " something and type /tkit add."
      log("press", msg)
      note(msg)
    end
    local x = st.extra or {}
    if now - last.find.t > CYCLE or x.reset then last.find.names = {} end      -- a pause, or every name had
    last.find.names = last.find.names or {}
    if x.from then last.find.names[x.from] = true end
    if x.name then last.find.names[x.name] = true end
    last.find.t = now
  end
  local p = { b = b, st = st, ran = ran, before = targetBefore, at = now,
              corpse = lastCorpse and now - lastCorpse.t <= 0.1 and lastCorpse.name or nil }
  if C_Timer then
    C_Timer.After(0, function() try("TargetKit choosing", prepare, true) end)    -- the next press: written fresh
    C_Timer.After(0.3, function() try(b.macro .. " result", afterPress, p) end)
  end
end

local function makeMarkers()
  for _, b in ipairs(BUTTONS) do
    if not b.mark then
      local mark = CreateFrame("Button", b.name .. "Mark", UIParent)          -- the macro's last line
      mark:SetSize(1, 1)
      mark:SetAlpha(0)
      mark:EnableMouse(false)
      mark:SetPoint("BOTTOMLEFT", UIParent, "BOTTOMLEFT", 0, 0)
      if hooksecurefunc then hooksecurefunc(mark, "Click", function() try(b.macro .. " press", onPress, b) end) end
      b.mark = mark
    end
  end
end

local function ensureMacros(create)                      -- make the three if they are missing (out of combat)
  if InCombatLockdown() or not GetMacroIndexByName then return end
  local made = {}
  for _, b in ipairs(BUTTONS) do
    local i = GetMacroIndexByName(b.macro)
    if i and i > 0 then
      b.written = nil                                    -- the next look writes it afresh
    elseif create then
      if GetNumMacros() < (MAX_ACCOUNT_MACROS or 120) then
        local body = b.body or compose(b, b.fixed(room(b)))
        CreateMacro(b.macro, b.icon, body, nil)
        b.written = nil
        made[#made + 1] = b.macro
        log("macros", b.macro .. ": made, " .. body)
      else
        note("your account macros are full, so " .. b.macro .. " could not be made. Free one and type /tkit macros.")
        log("WARN", b.macro .. ": not made, your account macros are full")
      end
    else
      log("macros", b.macro .. ": not in your macros (deleted?); /tkit macros makes it again")
    end
  end
  if #made > 0 then
    note("made the macros " .. table.concat(made, ", ") .. " (Escape > Macros, General tab): drag them to your bars."
      .. " TargetKit rewrites their text as you play, so leave it as it is.")
  end
end

-- ---------- events (the frame first: it also owns the keys) ----------
local ev = CreateFrame("Frame")

-- ---------- the find list ----------
-- Your target's name for the find list, or why there's none. 1.5.6 (the user: "Add my target does not work in alterac
-- valley on Irondeep Troggs"): there the game hides your target's name from addons, so the old answer "target
-- something first" was wrong; it says so now, and to type the name instead. how: what you did ("click Add my target").
local function targetForList(how)
  local n = nameOf("target")
  if n then return n end
  if yes(UnitExists, "target") then
    return nil, "the game hides your target's name from addons here (battlegrounds such as Alterac Valley), so"
      .. " TargetKit can't read it. Type the name instead (part of one is enough) and press Enter."
  end
  return nil, "target something first, then " .. how .. "."
end

local function addName(name)
  name = strtrim(name or "")
  if name == "" then return false, "type a name first (part of one is enough), or target something and use Add my target." end
  for _, w in ipairs(db.find) do
    if strlower(w) == strlower(name) then return false, w .. " is already on the find list." end
  end
  db.find[#db.find + 1] = name
  prepare(true)
  return true, "added " .. name .. " to the find list (" .. #db.find .. " on it). TK Find targets it, closest first."
end

local function removeName(name)
  for i, w in ipairs(db.find) do
    if strlower(w) == strlower(name or "") then
      table.remove(db.find, i)
      prepare(true)
      return true, "removed " .. w .. " from the find list."
    end
  end
  return false, (name or "?") .. " is not on the find list."
end

-- ---------- keys ----------
-- 1.1.0 (the user: "a minimap button would be nice too, for rebinding the macros (key combinations, key + key, should
-- be accepted)"). A key for each macro, saved in TargetKitDB and set again at every login as an override binding. It
-- runs the macro (1.4.0; no need to have it on a bar), it wins over the key's other uses while TargetKit is loaded, and your own key bindings stay as they were underneath: clear the key, or turn TargetKit off, and the key
-- does what it did before. WoW binds one key plus any of Shift, Ctrl and Alt, or mouse button 3 to 5 or the wheel; no
-- addon can bind two ordinary keys pressed together. Keys can't change in combat (the game forbids it).
local pendingKeys = false
local function applyKeys()                       -- returns { [button name] = what went wrong }
  local bad = {}
  if InCombatLockdown() then pendingKeys = true return bad end
  if not (ClearOverrideBindings and (SetOverrideBindingMacro or SetOverrideBinding)) then return bad end
  ClearOverrideBindings(ev)
  for _, b in ipairs(BUTTONS) do
    local key = db.keys[b.name]
    if key then
      if SetOverrideBindingMacro then SetOverrideBindingMacro(ev, true, key, b.macro)
      else SetOverrideBinding(ev, true, key, "MACRO " .. b.macro) end
      local now = GetBindingAction and GetBindingAction(key, true)
      if now == "MACRO " .. b.macro or not GetBindingAction then
        log("keys", b.macro .. " on " .. key)
      else
        local what = (now == nil or now == "") and "nothing" or tostring(now)
        log("WARN", b.macro .. " on " .. key .. ", but the key does " .. what .. " instead")
        bad[b.name] = b.macro .. "'s key " .. key .. " does something else (" .. what .. "). Set it again,"
          .. " or tell Claude: /reload saves the log."
        note("|cffff6060" .. bad[b.name] .. "|r")
      end
    end
  end
  return bad
end

local function keyText(key)
  if not key then return "|cff888888no key|r" end
  return (GetBindingText and GetBindingText(key)) or key
end

local function actionName(action)            -- what a key did before, in words; nil for nothing or one of ours
  if not action or action == "" then return nil end
  local clicked, macro = action:match("^CLICK ([^:]+)"), action:match("^MACRO (.+)$")
  for _, b in ipairs(BUTTONS) do if clicked == b.name or macro == b.macro then return nil end end
  return _G["BINDING_NAME_" .. action] or action
end

local function setKey(b, key)
  if InCombatLockdown() then return false, "keys can't change in combat; try again after it." end
  local before = GetBindingAction and actionName(GetBindingAction(key, true))
  for _, o in ipairs(BUTTONS) do if db.keys[o.name] == key then db.keys[o.name] = nil end end   -- one key, one macro
  db.keys[b.name] = key
  local bad = applyKeys()
  if bad[b.name] then return false, bad[b.name] end
  return true, b.macro .. " is on " .. keyText(key) .. " now" .. (before and (" (it was " .. before
    .. "; it does that again if you clear this key)") or "") .. "."
end

local function clearKey(b)
  if InCombatLockdown() then return false, "keys can't change in combat; try again after it." end
  if not db.keys[b.name] then return false, b.macro .. " has no key." end
  db.keys[b.name] = nil
  applyKeys()
  return true, b.macro .. " has no key now; the key does what it did before."
end

local MODIFIER = { LSHIFT = true, RSHIFT = true, LCTRL = true, RCTRL = true, LALT = true, RALT = true,
                   LMETA = true, RMETA = true }
local MOUSE = { MiddleButton = "BUTTON3", Button4 = "BUTTON4", Button5 = "BUTTON5" }    -- left and right: the interface's
local function withModifiers(key)                                                       -- the game's order: ALT-CTRL-SHIFT
  return (IsAltKeyDown() and "ALT-" or "") .. (IsControlKeyDown() and "CTRL-" or "") .. (IsShiftKeyDown() and "SHIFT-" or "")
    .. (IsMetaKeyDown and IsMetaKeyDown() and "META-" or "") .. key
end

-- ---------- the TargetKit window: keys and the find list (minimap button or /tkit) ----------
local panel, capturing, refreshPanel
local LIST_ROWS = 8

local function report(_, msg, typed)              -- typed: the answer to a /tkit command, so in chat too
  if typed then tell(msg) end
  log("window", msg)
  if panel then
    panel.status:SetText(msg)
    refreshPanel()
  end
end

local function stopCapture()
  capturing = nil
  if panel then
    panel.capture:EnableKeyboard(false)
    panel.capture:Hide()
  end
end

local function captured(key)
  local b = capturing
  stopCapture()
  if b then try("set a key", function() report(setKey(b, key)) end) end
end

local function startCapture(b)
  if InCombatLockdown() then report(false, "keys can't change in combat; try again after it.") return end
  capturing = b
  local c = panel.capture
  c.text:SetText("Press the key for " .. b.macro .. ",\nwith Shift, Ctrl or Alt if you like,\nor mouse button 3 to 5, or turn the"
    .. " mouse wheel.\n\nEscape or a left or right click cancels.")
  c:Show()
  c:EnableKeyboard(true)
  if c.SetPropagateKeyboardInput then c:SetPropagateKeyboardInput(false) end
end

local function backdrop(f, alpha)
  if f.SetBackdrop then
    f:SetBackdrop({ bgFile = "Interface\\Tooltips\\UI-Tooltip-Background", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border",
                    tile = true, tileSize = 16, edgeSize = 12, insets = { left = 3, right = 3, top = 3, bottom = 3 } })
    f:SetBackdropColor(0.04, 0.05, 0.07, alpha or 0.95)
    f:SetBackdropBorderColor(0.6, 0.8, 1, 0.8)
  end
end
local function label(parent, font, justify)
  local fs = parent:CreateFontString(nil, "OVERLAY", font or "GameFontHighlightSmall")
  fs:SetJustifyH(justify or "LEFT")
  return fs
end
local function button(parent, text, w, onClick)
  local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
  b:SetSize(w, 20)
  b:SetText(text)
  b:SetScript("OnClick", function(...) try("the " .. text .. " button", onClick, ...) end)
  return b
end
local function hover(frame, explain)
  frame:SetScript("OnEnter", function(self)
    if not GameTooltip then return end
    GameTooltip:SetOwner(self, "ANCHOR_TOP")
    GameTooltip:SetText(explain, 1, 1, 1, 1, true)
    GameTooltip:Show()
  end)
  frame:SetScript("OnLeave", function() if GameTooltip then GameTooltip:Hide() end end)
end

local function makePanel()
  panel = CreateFrame("Frame", "TargetKitPanel", UIParent, BackdropTemplateMixin and "BackdropTemplate" or nil)
  panel:SetSize(360, 486)
  panel:SetPoint("CENTER", UIParent, "CENTER", 0, 60)
  panel:SetFrameStrata("DIALOG")
  panel:SetClampedToScreen(true)
  panel:EnableMouse(true)
  panel:SetMovable(true)
  panel:RegisterForDrag("LeftButton")
  panel:SetScript("OnDragStart", panel.StartMoving)
  panel:SetScript("OnDragStop", panel.StopMovingOrSizing)
  backdrop(panel)
  if UISpecialFrames then table.insert(UISpecialFrames, "TargetKitPanel") end       -- Escape closes it
  local title = label(panel, "GameFontNormal")
  title:SetPoint("TOPLEFT", 14, -12)
  title:SetText("TargetKit " .. VERSION)
  local close = CreateFrame("Button", nil, panel, "UIPanelCloseButton")
  close:SetPoint("TOPRIGHT", -2, -2)

  local function head(text, hint, y)
    local h = label(panel, "GameFontNormalSmall")
    h:SetPoint("TOPLEFT", 14, y)
    h:SetText(text)
    local t = label(panel, "GameFontDisableSmall")
    t:SetPoint("TOPLEFT", 14, y - 14)
    t:SetWidth(332)
    t:SetText(hint)
  end

  head("Keys", "One key, with Shift, Ctrl or Alt if you like (Shift-F, Ctrl-Alt-3), or mouse button 3 to 5, or the wheel.", -40)
  panel.keys = {}
  for i, b in ipairs(BUTTONS) do
    local y = -78 - (i - 1) * 24
    local row = {}
    row.name = label(panel, "GameFontHighlight")
    row.name:SetPoint("TOPLEFT", 16, y - 3)
    row.name:SetText(b.macro)
    row.key = label(panel, "GameFontHighlightSmall")
    row.key:SetPoint("TOPLEFT", 132, y - 5)
    row.key:SetWidth(104)
    row.set = button(panel, "Set", 50, function() startCapture(b) end)
    row.set:SetPoint("TOPLEFT", 240, y)
    row.clear = button(panel, "Clear", 56, function() report(clearKey(b)) end)
    row.clear:SetPoint("LEFT", row.set, "RIGHT", 4, 0)
    hover(row.set, "Set the key for " .. b.macro .. ": click, then press the key, with Shift, Ctrl or Alt if you like.")
    hover(row.clear, "Take the key off " .. b.macro .. ". The key does what it did before.")
    panel.keys[i] = row
  end
  panel.bars = label(panel, "GameFontDisableSmall")
  panel.bars:SetPoint("TOPLEFT", 14, -152)
  panel.bars:SetWidth(332)

  head("Find list", "TK Find targets these, closest first. Part of a name is enough: \"thug\" finds Defias Thug.", -192)
  local input = CreateFrame("EditBox", "TargetKitPanelInput", panel, "InputBoxTemplate")
  input:SetSize(150, 20)
  input:SetPoint("TOPLEFT", 22, -226)
  input:SetAutoFocus(false)
  local function addTyped()
    report(addName(input:GetText()))
    input:SetText("")
    input:ClearFocus()
  end
  input:SetScript("OnEnterPressed", function() try("add a name", addTyped) end)
  input:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
  hover(input, "Type a name (or part of one) and press Enter to put it on the find list.")
  panel.input = input
  panel.add = button(panel, "Add", 50, addTyped)
  panel.add:SetPoint("LEFT", input, "RIGHT", 6, 0)
  panel.addTarget = button(panel, "Add my target", 110, function()
    local name, why = targetForList("click Add my target")
    if not name then report(false, why) return end
    report(addName(name))
  end)
  panel.addTarget:SetPoint("LEFT", panel.add, "RIGHT", 4, 0)
  hover(panel.addTarget, "Put the name of what you have targeted now on the find list.")

  panel.rows = {}
  panel.offset = 0
  for i = 1, LIST_ROWS do
    local y = -256 - (i - 1) * 20
    local row = {}
    row.name = label(panel, "GameFontHighlightSmall")
    row.name:SetPoint("TOPLEFT", 18, y - 4)
    row.name:SetWidth(246)
    row.remove = button(panel, "Remove", 70, function() report(removeName(row.value)) end)
    row.remove:SetPoint("TOPLEFT", 272, y)
    panel.rows[i] = row
  end
  panel.more = label(panel, "GameFontDisableSmall")
  panel.more:SetPoint("TOPLEFT", 18, -256 - LIST_ROWS * 20 - 2)
  panel:EnableMouseWheel(true)
  panel:SetScript("OnMouseWheel", function(_, delta)                                -- a long list scrolls
    panel.offset = panel.offset - delta
    refreshPanel()
  end)

  local y = -256 - LIST_ROWS * 20 - 22
  panel.debug = button(panel, "Debug: off", 96, function() SlashCmdList.TARGETKIT("debug") refreshPanel() end)
  panel.debug:SetPoint("TOPLEFT", 14, y)
  hover(panel.debug, "Print in chat, on every press, what the macro chose and why.")
  panel.macros = button(panel, "Make the macros", 120, function() SlashCmdList.TARGETKIT("macros") end)
  panel.macros:SetPoint("LEFT", panel.debug, "RIGHT", 4, 0)
  hover(panel.macros, "Make TK Find, TK Pickpocket and TK Sap again in your macros, if you deleted them.")
  panel.forget = button(panel, "Forget robbed", 110, function() SlashCmdList.TARGETKIT("forget") end)
  panel.forget:SetPoint("LEFT", panel.macros, "RIGHT", 4, 0)
  hover(panel.forget, "TK Pickpocket forgets whom you have robbed, and may try them again.")
  panel.status = label(panel, "GameFontDisableSmall")
  panel.status:SetPoint("BOTTOMLEFT", 14, 12)
  panel.status:SetWidth(332)

  -- the key catcher: over the whole window while you press the key
  local c = CreateFrame("Button", nil, panel)
  c:SetAllPoints(panel)
  c:SetFrameLevel(panel:GetFrameLevel() + 20)
  local shade = c:CreateTexture(nil, "BACKGROUND")
  shade:SetAllPoints(c)
  shade:SetColorTexture(0, 0, 0, 0.88)
  c.text = label(c, "GameFontHighlight", "CENTER")
  c.text:SetPoint("CENTER")
  c.text:SetWidth(320)
  c:EnableMouse(true)
  c:EnableMouseWheel(true)
  c:SetScript("OnKeyDown", function(_, key)
    if key == "ESCAPE" then stopCapture() report(false, "no key set.") return end
    if MODIFIER[key] then return end                                                -- wait for the key with it
    captured(withModifiers(key))
  end)
  c:SetScript("OnMouseDown", function(_, mouse)
    local key = MOUSE[mouse]
    if key then captured(withModifiers(key)) else stopCapture() report(false, "no key set.") end
  end)
  c:SetScript("OnMouseWheel", function(_, delta)
    captured(withModifiers(delta > 0 and "MOUSEWHEELUP" or "MOUSEWHEELDOWN"))
  end)
  c:Hide()
  panel.capture = c
  panel:SetScript("OnShow", function() refreshPanel() end)
  panel:SetScript("OnHide", stopCapture)
  panel:Hide()
end

refreshPanel = function()
  if not panel then return end
  for i, b in ipairs(BUTTONS) do
    local row = panel.keys[i]
    row.key:SetText(keyText(db.keys[b.name]))
    if db.keys[b.name] then row.clear:Enable() else row.clear:Disable() end
  end
  panel.offset = math.max(0, math.min(panel.offset, #db.find - LIST_ROWS))
  for i, row in ipairs(panel.rows) do
    local name = db.find[panel.offset + i]
    row.value = name
    if name then
      row.name:SetText(name)
      row.remove:Show()
    else
      row.name:SetText(i == 1 and #db.find == 0 and "|cff888888empty: type a name above, or target something and"
        .. " click Add my target|r" or "")
      row.remove:Hide()
    end
  end
  local below = #db.find - panel.offset - LIST_ROWS
  panel.more:SetText((panel.offset > 0 or below > 0) and ("scroll for more: " .. panel.offset .. " above, "
    .. math.max(below, 0) .. " below") or "")
  panel.debug:SetText(debug and "Debug: on" or "Debug: off")
  panel.bars:SetText("On your bars: drag TK Find, TK Pickpocket or TK Sap from Escape > Macros (General tab)."
    .. " TargetKit rewrites their text as you play, so leave it as it is.")
end

local function togglePanel()
  if not panel then makePanel() end
  if panel:IsShown() then panel:Hide() else panel:Show() end
end

-- ---------- the minimap button ----------
-- A Sap icon on the minimap's edge: click it for the TargetKit window, drag it around the edge to move it (the place is
-- saved in TargetKitDB, account-wide, and kept through relogs and restarts). /tkit minimap hides or brings it back.
local mmButton
local function placeButton()
  local a = math.rad(db.minimap.angle or 235)
  local r = (Minimap:GetWidth() or 140) / 2 + 10
  mmButton:ClearAllPoints()
  mmButton:SetPoint("CENTER", Minimap, "CENTER", math.cos(a) * r, math.sin(a) * r)
end

local function makeMinimapButton()
  if mmButton or not Minimap then return end
  mmButton = CreateFrame("Button", "TargetKitMinimapButton", Minimap)
  mmButton:SetSize(31, 31)
  mmButton:SetFrameStrata("MEDIUM")
  mmButton:SetFrameLevel(8)
  mmButton:RegisterForClicks("AnyUp")
  mmButton:RegisterForDrag("LeftButton")
  mmButton:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")
  local border = mmButton:CreateTexture(nil, "OVERLAY")
  border:SetSize(53, 53)
  border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder")
  border:SetPoint("TOPLEFT")
  local back = mmButton:CreateTexture(nil, "BACKGROUND")
  back:SetSize(20, 20)
  back:SetTexture("Interface\\Minimap\\UI-Minimap-Background")
  back:SetPoint("TOPLEFT", 7, -5)
  local icon = mmButton:CreateTexture(nil, "ARTWORK")
  icon:SetSize(17, 17)
  icon:SetTexture("Interface\\Icons\\Ability_Sap")
  icon:SetTexCoord(0.05, 0.95, 0.05, 0.95)
  icon:SetPoint("TOPLEFT", 7, -6)
  mmButton:SetScript("OnClick", function() try("open the window", togglePanel) end)
  mmButton:SetScript("OnDragStart", function(self)
    self:SetScript("OnUpdate", function()
      local mx, my = Minimap:GetCenter()
      local px, py = GetCursorPosition()
      local s = Minimap:GetEffectiveScale()
      db.minimap.angle = math.floor(math.deg((math.atan2 or atan2)(py / s - my, px / s - mx)) + 0.5) % 360
      placeButton()
    end)
  end)
  mmButton:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
  hover(mmButton, "|cff9ad0ffTargetKit|r\nClick: the keys for TK Find, TK Pickpocket and TK Sap, and the find list.\n"
    .. "Drag: move this button around the minimap (the place is kept).")
  placeButton()
  if db.minimap.hide then mmButton:Hide() else mmButton:Show() end
end

-- ---------- events ----------
ev:RegisterEvent("PLAYER_LOGIN")
ev:RegisterEvent("PLAYER_REGEN_DISABLED")                -- fires just before combat locks the macros
ev:RegisterEvent("PLAYER_REGEN_ENABLED")
ev:RegisterEvent("UNIT_SPELLCAST_SUCCEEDED")
ev:RegisterEvent("UI_ERROR_MESSAGE")
for _, e in ipairs({ "UNIT_SPELLCAST_FAILED", "PLAYER_TARGET_CHANGED", "ADDON_ACTION_BLOCKED",
                    "ADDON_ACTION_FORBIDDEN", "UPDATE_MOUSEOVER_UNIT", "NAME_PLATE_UNIT_ADDED",
                    "PLAYER_SOFT_ENEMY_CHANGED" }) do
  pcall(ev.RegisterEvent, ev, e)
end
local function outcome(...)                              -- something that came of the last press
  if watching and GetTime() <= watching.untilT then log("result", watching.macro .. ": " .. table.concat({ ... }, " ")) end
end
local pendingMacros = false
local acc = 0
ev:SetScript("OnUpdate", function(_, dt)
  acc = acc + (dt or 0)
  if acc < 0.2 then return end
  acc = 0
  if db and not InCombatLockdown() then try("TargetKit choosing", look, false) end
end)

local function onEvent(_, event, a1, a2, a3)
  if event == "PLAYER_LOGIN" then
    TargetKitDB = TargetKitDB or {}
    db = TargetKitDB
    for _, line in ipairs(early) do store(line) end
    early = {}
    local build = GetBuildInfo and select(2, GetBuildInfo())
    log("addon", "TargetKit " .. VERSION .. " loaded" .. (build and (", game build " .. build) or "")
      .. "; act on key down " .. cvar("ActionButtonUseKeyDown") .. ", enemy nameplates " .. cvar("nameplateShowEnemies")
      .. ", friendly nameplates " .. cvar("nameplateShowFriends") .. ", soft enemy target " .. cvar("SoftTargetEnemy")
      .. ", nameplate range " .. cvar("nameplateMaxDistance") .. "; find list: " .. #(db.find or {}) .. " names")
    db.find = db.find or {}
    db.picked = db.picked or {}
    db.keys = db.keys or {}
    db.minimap = db.minimap or {}
    for g, t in pairs(db.picked) do if time() - t >= KEEP_PICKED then db.picked[g] = nil end end
    makeMarkers()
    if InCombatLockdown() then pendingMacros = true else ensureMacros(not db.macrosMade); db.macrosMade = true end
    prepare(true)
    applyKeys()
    pcall(makeMinimapButton)
  elseif event == "PLAYER_REGEN_DISABLED" then
    resetMacros()
  elseif event == "PLAYER_REGEN_ENABLED" then
    if pendingMacros then pendingMacros = false; ensureMacros(not db.macrosMade); db.macrosMade = true end
    prepare(true)                                        -- out of combat again: look and write
    if pendingKeys then pendingKeys = false; applyKeys() end
  elseif event == "UNIT_SPELLCAST_SUCCEEDED" then
    if a1 == "player" then                                -- with no target, a cast goes to your soft target (1.5.10)
      local soft = shown("softenemy")
      outcome("cast", spellName(a3) or tostring(a3), "on", shown("target")
        or (soft and (soft .. " (your soft target)")) or "no target")
    end
    if a1 == "player" and a3 == PICK_POCKET and db then        -- robbed: skip it from now on
      local g = UnitGUID("target")
      if known(g) then db.picked[g] = time() end
    end
  elseif event == "UNIT_SPELLCAST_FAILED" then
    if a1 == "player" then outcome(spellName(a3) or tostring(a3), "failed") end
  elseif event == "PLAYER_TARGET_CHANGED" then
    rememberName("target")
    if yes(UnitIsDeadOrGhost, "target") and yes(UnitCanAssist, "player", "target") == false then
      lastCorpse = { t = GetTime(), name = shown("target", "?") }   -- a press that lets it go says so (1.5.11)
    end
    outcome("target now", shown("target", "none"))
  elseif event == "UPDATE_MOUSEOVER_UNIT" then
    rememberName("mouseover")
  elseif event == "NAME_PLATE_UNIT_ADDED" or event == "PLAYER_SOFT_ENEMY_CHANGED" then
    if a1 and event == "NAME_PLATE_UNIT_ADDED" then rememberName(a1) end
    try("TargetKit choosing", look, false, true)                       -- someone new in sight: look now
  elseif event == "ADDON_ACTION_BLOCKED" or event == "ADDON_ACTION_FORBIDDEN" then
    if a1 == "TargetKit" then
      log("ERROR", "the game blocked TargetKit from " .. tostring(a2) .. " (" .. event .. ")")
      note("|cffff6060the game blocked TargetKit from " .. tostring(a2) .. "|r. It's in the log: /tkit log.")
    end
  elseif event == "UI_ERROR_MESSAGE" then
    local msg = type(a2) == "string" and a2 or a1                -- (type, message); older clients: (message)
    outcome("the game said:", tostring(msg))
    local none = { SPELL_FAILED_TARGET_NO_POCKETS, ERR_ALREADY_PICKPOCKETED }
    for _, s in ipairs(none) do
      if s and msg == s and db then                               -- already robbed (by you before, or the game says so)
        local g = UnitGUID("target")
        if known(g) then db.picked[g] = time() end
      end
    end
  end
end
ev:SetScript("OnEvent", function(...)
  local _, event = ...
  try("event " .. tostring(event), onEvent, ...)
end)

-- ---------- /tkit ----------
SLASH_TARGETKIT1 = "/tkit"
SLASH_TARGETKIT2 = "/targetkit"
local function slash(msg)
  msg = strtrim(msg or "")
  local cmd, rest = msg:match("^(%S*)%s*(.-)$")
  cmd = strlower(cmd or "")
  if cmd == "" then
    togglePanel()
  elseif cmd == "add" then
    local name, why = rest, nil
    if name == "" then name, why = targetForList("type /tkit add") end
    if not name then tell(why) return end
    local _, said = addName(name)
    report(nil, said, true)
  elseif cmd == "remove" or cmd == "del" then
    local _, said = removeName(rest)
    report(nil, said, true)
  elseif cmd == "list" then
    tell(#db.find == 0 and "the find list is empty. /tkit add <name> adds one."
      or ("find list: " .. table.concat(db.find, ", ")))
  elseif cmd == "clear" then
    db.find = {}
    prepare(true)
    report(true, "the find list is empty now.", true)
  elseif cmd == "macros" then
    if InCombatLockdown() then tell("not in combat: try again after it.") return end
    ensureMacros(true)
    prepare(true)
    tell("macros checked: TK Find, TK Pickpocket, TK Sap (Escape > Macros, General tab).")
  elseif cmd == "forget" then
    db.picked = {}
    tell("forgot which units you have pickpocketed: TK Pickpocket may try them again.")
  elseif cmd == "skull" then
    db.skull = db.skull == false
    prepare(true)
    tell("TK Find's skull " .. (db.skull and "on: the target it finds gets the skull marker." or "off.")
      .. " /tkit skull turns it " .. (db.skull and "off." or "back on."))
  elseif cmd == "chat" then
    db.chat = not db.chat
    tell("chat messages " .. (db.chat and "on: what TargetKit notices by itself (nobody near, warnings, errors) shows"
      .. " here too. /tkit chat turns them off." or "off: what TargetKit notices goes to the log only (/tkit log)."))
  elseif cmd == "debug" then
    debug = not debug
    tell("debug " .. (debug and "on: each press prints what it chose and the macro it ran." or "off."))
  elseif cmd == "log" then
    local l = db.log or {}
    if strlower(rest) == "clear" then
      db.log = {}
      tell("the log is empty now.")
    elseif #l == 0 then
      tell("the log is empty.")
    else
      local n = tonumber(rest) or 15
      tell("log, the last " .. math.min(n, #l) .. " of " .. #l .. " lines (/reload saves it to disk):")
      for i = math.max(1, #l - n + 1), #l do print("  " .. l[i]) end
    end
  elseif cmd == "minimap" then
    db.minimap.hide = not db.minimap.hide
    if not mmButton then pcall(makeMinimapButton) end
    if mmButton then if db.minimap.hide then mmButton:Hide() else mmButton:Show() end end
    tell("minimap button " .. (db.minimap.hide and "hidden. /tkit minimap brings it back." or "shown."))
  else
    tell(VERSION .. ". /tkit alone (or the minimap button) opens the window: keys for the macros and the find list.")
    tell("Macros: TK Find, TK Pickpocket, TK Sap (Escape > Macros, General tab), or give them keys in the window.")
    tell("TargetKit writes its choice into those macros as you play (out of combat), so use them as they are: a"
      .. " macro of your own can't run them (the game doesn't run a macro from inside another).")
    tell("/tkit add <name>: put a name (or part of one) on the find list; /tkit add alone adds your target's name.")
    tell("/tkit remove <name>, /tkit list, /tkit clear: change or see the find list.")
    tell("/tkit macros: make the three macros again if you deleted them. /tkit forget: TK Pickpocket forgets whom it robbed.")
    tell("/tkit debug: print what each press chose and why. /tkit minimap: hide or bring back the minimap button.")
    tell("/tkit chat: show in chat what TargetKit notices by itself (nobody near, warnings, errors); off by default,"
      .. " it all goes to the log.")
    tell("/tkit skull: TK Find puts the skull marker on the target it finds (on by default); again to turn it off.")
    tell("/tkit log: the last 15 lines of the log (every press, what came of it, errors); /tkit log 40 for more,"
      .. " /tkit log clear to empty it. /reload saves it to disk.")
  end
end
SlashCmdList.TARGETKIT = function(msg) try("/tkit " .. tostring(msg or ""), slash, msg) end
