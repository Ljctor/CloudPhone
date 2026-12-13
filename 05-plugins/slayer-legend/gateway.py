"""Slayer Legend plugin, gateway side (loaded by the gateway's plugin loader).

This file only builds the ports from the gateway's context
(features/ports.py: screenshots, analysis, the guarded tap, hold and
swipe, alerts, the clock, state.json) and wires the features together.
Each feature is in features/, with its rules beside it as a pure module
(features/<feature>_rules.py); the screens are read by the analysis
modules beside this file (screens.py, stage.py, gold.py, mine.py,
gold_scroll.py, emerald_mask.py, trace.py, stage_select.py,
battle_controls.py, soul_weapon.py, soul_counters.py, with the pixel font of pixel_font.py) and every move on the game
goes through the navigation guard (nav.py, navigation.json).

Routes, under /api/v1/plugins/slayer-legend:

GET  /emerald-mask[?counter=diamond]   features/counters.py
GET  /game                             features/game.py (the game's state, scanned)
GET  /screen[?known=N], /stages        features/screen.py
GET, POST /stage-search                features/stage_search.py
GET  /launch, POST /launch             features/launch.py
GET  /trace, /trace/graph, POST /trace features/trace.py
GET  /gold, /gold-font                 features/gold.py
GET  /mine, POST /mine, /mine/timer    features/mine.py
GET  /mode, POST /mode, /mode/timer    features/mode.py
GET  /engravings, /engraving?id=N      features/engraving.py
GET  /loadout, POST /loadout           features/engraving.py
GET, POST, DELETE /lease               features/lease.py (ports.Lease)
GET  /enabled, POST /enabled           features/power.py (the plugin's on/off switch)
GET  /watchdog                         features/watchdog.py
GET  /farming, POST /farming           features/stage_change.py (its real/plan switches; the soul
                                       weapon's and the engraving's real/off, features/soul_weapon.py)
GET  /templates                        templates.json as it is: {French template: English}, the
                                       English of every status text the plugin answers with
                                       ({template, params}, features/texts.py), for the page

A refused request answers {error_t}, a status text; a status the page
shows is {..._t} (message_t, text_t), never a French sentence. Records
and phone alerts are English.

The mode and its timer, the mine's floor, area, timer and on/off, each
farming mode's loadout (its stage, Battle settings preset, soul weapon
and engraving), the highest stage seen farmed and the watchdog's repairs
of the last hour are kept in the plugin's data directory (state.json,
written when they change) and restored when the gateway starts: farming
and a timed mode go on after a gateway restart.
"""

import importlib.util
import json
import os


def load_sibling(directory, name):
    """A module beside this file ("mine") or in features/ ("features/mine")."""
    spec = importlib.util.spec_from_file_location(f"cloudphone_plugin_slayer_legend_{name.replace('/', '_')}",
                                                  os.path.join(directory, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def setup(context):
    # Each plugin instance owns one module graph. Factories and readers share
    # the same calibrated modules; no global cache survives an application.
    modules = {}

    def module(name):
        if name not in modules:
            modules[name] = load_sibling(context.directory, name)
        return modules[name]

    def feature(name):
        return module(f"features/{name}")

    ports = feature("ports").build(context, module("nav"))
    screens, stage, values = module("screens"), module("stage"), feature("values")
    with open(os.path.join(context.directory, "stages.json"), encoding="utf-8") as f:
        table = json.load(f)
    timer = feature("timer_rules")
    engraving = feature("engraving").engraving(ports, feature("engraving_rules"),
                                               executor_shapes=feature("engraving_setup_rules").ROTATION_PIVOTS)
    screen_rules = feature("screen_rules")
    # Composition root: readers know pixels, facts own persistence, observation
    # owns bounded work, and the facade exposes their stable public API.
    game_feature = feature("game")
    game_rules = feature("game_rules")
    game_readers = feature("game_readers")
    observation = feature("game_observation")
    examples = feature("screen_examples").examples(
        context.directory, context.data_dir, getattr(context, "prefix", "/api/v1/plugins/slayer-legend"))
    readers = game_readers.ReaderRegistry(screens, game_rules, game_readers.reader_table(
        screens, stage, module("stage_select"), module("gold"), module("soul_counters"), module("soul_weapon"),
        module("engraving_screen"), module("battle_controls"), screen_rules, table, engraving["api"]["table"],
        module("cube_balance"), module("top_currencies"), module("equipment_l3"),
        resource_balances=module("resource_balances"), bond=module("bond")),
        context=game_readers.stage_context(stage))
    facts = feature("game_facts").FactStore(ports, game_rules)
    pipeline = observation.ObservationPipeline(ports, readers, facts,
        archive=feature("screenshot_archive").archive(ports.data_path("screenshots")))
    producer = observation.CaptureProducer(ports, pipeline)
    game = game_feature.game(ports, game_rules, facts, pipeline, producer, examples=examples["enrich"])
    ports.game = game["api"]
    mine = feature("mine").mine(ports, screens, module("mine"), feature("mine_rules"), timer, values)
    launch = feature("launch").launch(ports, screens, feature("launch_rules"))
    soul = {"feature": feature("soul_weapon").soul_weapon, "reader": module("soul_weapon"),
            "rules": feature("soul_weapon_rules"), "table": engraving["api"]["table"],
            "loadout": engraving["api"]["loadout"],
            "revision": engraving["api"]["revision"],
            "applicability": engraving["api"]["applicability"],
            "engraving": {"setup": feature("engraving_setup").engraving_setup, "screen": module("engraving_screen"),
                          "rules": feature("engraving_setup_rules"), "variant": engraving["api"]["variant"]}}
    farming = feature("stage_change").stage_change(ports, screens, module("stage_select"), module("battle_controls"),
                                                   feature("stage_change_rules"), table, soul,
                                                   write_png=feature("soul_weapon").write_png,
                                                   bond={"setup": feature("bond_setup").bond_setup,
                                                         "reader": module("bond"),
                                                         "every": feature("bond_setup").BOND_EVERY})
    mode = feature("mode").mode(ports, feature("mode_rules"), timer, values, mine["api"], screens,
                                module("gold_scroll"), engraving["api"], farming["api"], feature("mode_setup").mode_setup, launch["api"])
    farming["api"]["bind_agent_context"](lambda: mode["api"]["state"]()["mode"] == "agent"
                                        and mode["api"]["state"]()["state"] not in ("moving", "waiting")
                                        and not mine["api"]["state"]()["enabled"])
    minigame = feature("minigame").minigame(ports, module("minigame"), feature("minigame_rules"),
                                            mode["api"]["state"], screens, launch=launch["api"],
                                            write_png=feature("soul_weapon").write_png,
                                            parked=farming["api"]["parked"], unpark=farming["api"]["unpark"])
    gold = feature("gold").gold(ports, screens, stage, module("gold"), feature("gold_rules"),
                                module("soul_counters"), table, module("gold_scroll"))
    refresh = feature("resource_refresh").resource_refresh(
        ports, screens, module("nav"), module("equipment_l3"), module("soul_weapon"), module("scrolling"),
        mode["api"], farming["api"], gold["api"], feature("resource_refresh_rules"),
        loadout=engraving["api"]["loadout"])
    mode["api"]["resource_refresh_by"](refresh["api"]["state"])
    progression = feature("progression").progression(
        ports, game["api"], game_rules,
        historical=examples["enrich"](game_rules.answer({}))["screens"], resource_refresh=refresh["api"])
    watchdog = feature("watchdog").watchdog(ports, screens, stage, feature("watchdog_rules"),
                                            lambda number: screen_rules.name_numeral(table, stage, number),
                                            mode["api"], mine["api"], launch["api"], engraving["api"]["loadout"],
                                            farming["api"], gold["api"])
    rate_history = feature("rate_history").rate_history(
        ports, feature("gold_rules"), mode["api"], engraving["api"], game["api"], watchdog["api"], table,
        module("screens"), module("gold_scroll"))
    # The farming modes' automatic stage (L3, gold or souls per hour per
    # stage, the best one).
    gold_scroll = module("gold_scroll")
    stage_search = feature("stage_search").stage_search(
        ports, feature("stage_search_rules"), table, mode["api"], engraving["api"], game["api"],
        scroll=lambda shot: gold_scroll.rate_state(shot, screens.look))
    # The overlay's tone reads the watchdog's last look.
    mode["api"]["watched_by"](watchdog["api"]["look"])
    features = [
        game,
        rate_history,
        stage_search,
        examples,
        feature("power").power(ports),
        feature("lease").lease(ports),
        feature("counters").counters(ports, module("emerald_mask")),
        feature("screen").screen(ports, screens, stage, screen_rules, values, table),
        feature("oral_feedback").oral_feedback(context.directory),
        feature("navigation_debug").navigation_debug(ports, module("nav"), context.directory, screens,
            geometry={"engraving": module("engraving_screen"), "soul_weapon": module("soul_weapon")}),
        launch,
        feature("trace").trace(ports, screens, module("trace"), feature("screenshot_archive"), game["api"]["scan_visible"],
            on_spend=lambda at: gold["api"]["observe_spend"]("enhance", at)),
        gold,
        refresh,
        progression,
        mine,
        minigame,
        farming,
        mode,
        engraving,
        watchdog,
    ]
    runtime = feature("runtime_status")
    features.append(runtime.runtime_status(ports, [
        *runtime.observation_sources(pipeline, producer),
        ("overlay", runtime.overlay_source),
        ("mode_selector", runtime.selector_source(mode["api"]["state"])),
        ("mode_battle_settings", runtime.battle_settings_source(mode["api"]["state"],
             farming["api"].get("setup_progress", lambda: {}))),
        ("navigation", runtime.navigation_source(mode["api"]["state"],
             farming["api"].get("navigation_status", lambda: {}))),
        ("resources", runtime.resource_source(refresh["api"]["state"], game["api"]["facts"],
             feature("resource_refresh_rules").RESOURCE_FIELDS)),
        ("progression", runtime.feature_source(progression["api"]["state"])),
        ("rates", runtime.feature_source(rate_history["api"]["state"])),
        ("watchdog", runtime.feature_source(watchdog["api"]["look"])),
        ("launch", runtime.feature_source(launch["api"]["state"])),
        ("mine", runtime.feature_source(mine["api"]["state"])),
        ("engraving", runtime.engraving_source(farming["api"].get("soul_weapon_state", lambda: {}), mode["api"]["state"])),
    ]))
    # Every feature registered its part of state.json: an old highest.json
    # becomes state.json now.
    ports.store.flush()
    with open(os.path.join(context.directory, "templates.json"), encoding="utf-8") as f:
        templates = json.load(f)

    async def handle_templates(request):
        return context.json(templates)

    features.append({"routes": [("GET", "/templates", handle_templates)]})
    for part in features:
        context.app.on_startup.extend(part.get("startup", []))
        context.app.on_shutdown.extend(part.get("shutdown", []))
        for method, path, handler in part["routes"]:
            add = {"GET": context.add_get, "POST": context.add_post,
                   "DELETE": getattr(context, "add_delete", None)}[method]
            # An older gateway without add_delete: that route is left out.
            if add:
                add(path, handler)
