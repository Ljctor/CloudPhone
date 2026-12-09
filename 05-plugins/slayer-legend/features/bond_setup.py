"""Puts the gold skills on the Miho <> Lictor bond (the user, 2026-12-09:
« tu dois pouvoir mettre les bonus gold tout seul aussi pour le farm sur
le bond Lictor <> Miho »), as one step of Gold Farming's setup, under the
stage change's lease.

Route, every move guarded (navigation.json) and every screen read fresh
(bond.py, on the user's captures of 2026-11-24): battle -> Companion tab ->
the Bond of Friendship button -> Miho -> the player's (Lictor's) tab. Both
slots read: gold (Gold Rush, Gold Rush II) -> nothing to do. A slot read
another skill -> that slot, the gold skill's cell in « Enhance Bond »
(found by its icon), Select, then the slot must read that gold skill. A
slot unread -> nothing is changed blind. The minus badge (removes a skill)
is never pressed. Then back: the pair's back arrow, the hub's red X, the
Companion panel closed by the stage change's own to_battle.

Anything unexpected (a cost or a confirmation after Select, a screen not
recognised) stops the step with the screen kept (failures/bond.png); the
caller logs it and farming goes on.
"""

BOND_EVERY = 6 * 3600
COMPANION_TAB = (0.585, 0.966)
BOND_BUTTON = (0.79, 0.497)
MIHO = (0.87, 0.665)
LICTOR_TAB = (0.294, 0.66)
PAIR_BACK = (0.115, 0.96)
HUB_CLOSE = (0.115, 0.96)
PICKER_CLOSE = (0.5, 0.87)
# After a tap on a picker cell, before Select (the cell lights).
CHOOSE_WAIT = 0.4
GOLD_NAMES = {"gold_rush": "Gold Rush", "gold_rush_ii": "Gold Rush II"}


def bond_setup(ports, screens, bond, look, settle, tap, to_battle, keep, Stop):
    """ensure(): the Miho-Lictor slots gold, from and back to the plain
    battle: {"changed": [slot names set]}; Stop when it could not."""

    def lictor_pair(shot):
        return bond.miho_lictor(shot)

    def slots(shot):
        skills = bond.slot_skills(shot) if bond.miho_lictor(shot) else []
        return skills if bond.wanted(skills) is not None else None

    def seen(shot):
        return {"look": screens.look(shot)}

    async def failed(shot, why, **params):
        keep("bond", shot)
        raise Stop(why, **params)

    async def open_pair():
        shot = await to_battle()
        await tap(shot, "battle", "menu_companion", COMPANION_TAB)
        shot, tab = await settle(screens.open_tab, accept=lambda value: value == (.585, "companion"))
        if tab != (.585, "companion"):
            await failed(shot, "lien Miho-Lictor : panneau Companion non reconnu")
        await tap(shot, "companion", "bond", BOND_BUTTON, verified=True)
        shot, hub = await settle(bond.hub)
        if not hub:
            await failed(shot, "lien Miho-Lictor : écran Bond of Friendship non reconnu")
        await tap(shot, "bond_hub", "miho", MIHO, seen=await ports.analyse(seen, shot))
        shot, mine = await settle(bond.miho)
        if not mine:
            await failed(shot, "lien Miho-Lictor : paires de Miho non reconnues")
        if not await ports.analyse(lictor_pair, shot):
            await tap(shot, "bond_pair", "tab_1", LICTOR_TAB, seen=await ports.analyse(seen, shot))
            shot, chosen = await settle(lictor_pair)
            if not chosen:
                await failed(shot, "lien Miho-Lictor : onglet Lictor non sélectionné")
        return shot

    async def set_slot(shot, slot, key):
        move = ("slot_top", "slot_bottom")[slot]
        await tap(shot, "bond_pair", move, bond.SLOT_TAPS[slot], verified=True, seen=await ports.analyse(seen, shot))
        shot, opened = await settle(bond.picker)
        if not opened:
            await failed(shot, "lien Miho-Lictor : Enhance Bond ne s’ouvre pas")
        cell = await ports.analyse(bond.pick_cell, shot, key)
        if cell is None or cell == await ports.analyse(bond.minus_cell, shot):
            await tap(shot, "bond_picker", "close", PICKER_CLOSE, seen=await ports.analyse(seen, shot))
            await failed(shot, "lien Miho-Lictor : {skill} introuvable dans Enhance Bond", skill=GOLD_NAMES[key])
        await tap(shot, "bond_picker", "choose", bond.pick_tap(cell), verified=True,
                  seen=await ports.analyse(seen, shot))
        await ports.clock.sleep(CHOOSE_WAIT)
        shot = await look()
        if not await ports.analyse(bond.picker, shot):
            await failed(shot, "lien Miho-Lictor : écran inattendu après le choix de {skill}", skill=GOLD_NAMES[key])
        await tap(shot, "bond_picker", "select", bond.SELECT_TAP, verified=True, seen=await ports.analyse(seen, shot))
        shot, skills = await settle(slots, accept=lambda value: value is not None and value[slot] == key)
        if skills is None or skills[slot] != key:
            # A cost, a confirmation or anything else: stop, screen kept.
            await failed(shot, "lien Miho-Lictor : {skill} non vérifié après Select", skill=GOLD_NAMES[key])
        return shot

    async def leave(shot):
        """Back to the plain battle through recognised screens only."""
        if await ports.analyse(bond.picker, shot):
            await tap(shot, "bond_picker", "close", PICKER_CLOSE, seen=await ports.analyse(seen, shot))
            shot, _ = await settle(bond.pair)
        if await ports.analyse(bond.pair, shot):
            await tap(shot, "bond_pair", "back", PAIR_BACK, seen=await ports.analyse(seen, shot))
            shot, _ = await settle(bond.hub)
        if await ports.analyse(bond.hub, shot):
            await tap(shot, "bond_hub", "close", HUB_CLOSE, seen=await ports.analyse(seen, shot))
            await settle(screens.open_tab, accept=lambda value: value == (.585, "companion"))
        await to_battle()

    async def ensure():
        changed = []
        try:
            shot = await open_pair()
            shot, skills = await settle(slots, accept=lambda value: value is not None)
            plan = bond.wanted(skills) if skills is not None else None
            if plan is None:
                await failed(shot, "lien Miho-Lictor : emplacements illisibles, rien n’est changé")
            for slot, key in sorted(plan.items()):
                shot = await set_slot(shot, slot, key)
                changed.append(GOLD_NAMES[key])
            if plan:
                shot, skills = await settle(slots, accept=lambda value: value is not None)
                if not skills or not all(skill in bond.GOLD for skill in skills):
                    await failed(shot, "lien Miho-Lictor : bonus gold non vérifiés")
                ports.log("warning", "Bond of Friendship: Miho <> Lictor set to gold (" + ", ".join(changed) + ")",
                          notify=True)
            else:
                ports.log("normal", "Bond of Friendship: Miho <> Lictor already gold (Gold Rush, Gold Rush II)")
        except BaseException:
            try:
                await leave(await look())
            except Exception as e:  # the first failure is the one told
                ports.log("warning", f"Bond of Friendship: way back failed too ({e})")
            raise
        await leave(await look())
        return {"changed": changed}

    return {"ensure": ensure}
