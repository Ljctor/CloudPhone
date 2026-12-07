"""The launch's steps (features/launch_rules.py) and the launch itself
(features/launch.py) on fake ports, the sign-in screen above all: "Sign in
with Google" once per launch, Google's chooser only when it lists exactly
one account, never Apple's button; and Google's chooser read from
uiautomator (ports.chooser_window, ports.accounts).
Run: python3 -m unittest test_launch"""

import asyncio
import contextlib
import importlib.util
import os
import types
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def load(name):
    spec = importlib.util.spec_from_file_location(f"slayer_legend_{name.replace('/', '_')}",
                                                  os.path.join(HERE, f"{name}.py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


rules = load("features/launch_rules")
launch = load("features/launch")
ports_module = load("features/ports")
screens = load("screens")
nav = load("nav")


def steps(screens_seen, every=rules.LOOK_EVERY):
    """The moves for screens seen one look apart."""
    memory, moves = rules.fresh(), []
    for i, screen in enumerate(screens_seen):
        move, memory = rules.step(screen, memory, 100.0 + every * i)
        moves.append(move)
    return moves


class SignInSteps(unittest.TestCase):
    def test_calibrated_loading_waits_past_unknown_limit_without_input(self):
        self.assertEqual(steps(["loading"] * 30), ["wait"] * 30)
        memory = {**rules.fresh(), "seen_other": 1.0}
        move, memory = rules.step("loading", memory, 90.0)
        self.assertEqual((move, memory["seen_other"]), ("wait", None))

    def test_unknown_popup_still_blocks(self):
        self.assertEqual(steps(["other"] * 30)[-1], "blocked_other")

    def test_google_once_then_its_chooser_then_the_save(self):
        self.assertEqual(steps(["sign_in", "sign_in", "chooser_one", "other", "save"]),
                         ["sign_in", "wait", "choose_account", "wait", "confirm"])

    def test_the_sign_in_screen_back_is_for_the_user(self):
        moves = steps(["sign_in"] + ["sign_in"] * 10)
        self.assertEqual(moves.count("sign_in"), 1, "one try per launch")
        self.assertEqual(moves[-1], "blocked_sign_in")
        self.assertEqual(moves[1:7], ["wait"] * 6, "inside SIGN_IN_WAIT: the chooser may be coming")

    def test_a_chooser_with_none_or_several_accounts_stops(self):
        self.assertEqual(steps(["sign_in", "chooser_other"]), ["sign_in", "blocked_chooser"])

    def test_the_one_account_is_chosen_once(self):
        self.assertEqual(steps(["sign_in", "chooser_one", "chooser_one"]), ["sign_in", "choose_account", "wait"])

    def test_a_chooser_the_launch_did_not_open_is_not_tapped(self):
        self.assertEqual(steps(["chooser_one"]), ["wait"])

    def test_the_title_and_save_as_before(self):
        self.assertEqual(steps(["title", "save"]), ["start", "confirm"])


class Guard(unittest.TestCase):
    def test_google_is_allowed_apple_never(self):
        self.assertIsNone(nav.guard("sign_in", "google", *screens.SIGN_IN_GOOGLE_TAP))
        self.assertIn("forbidden", nav.guard("sign_in", "apple", 0.5, 0.812))
        self.assertIn("not where", nav.guard("sign_in", "google", 0.5, 0.812))

    def test_the_account_needs_its_reading(self):
        self.assertIn("needs a check", nav.guard("account_chooser", "account", 0.5, 0.5))
        self.assertIsNone(nav.guard("account_chooser", "account", 0.5, 0.5, verified=True))


GMS_FOCUS = ("  mCurrentFocus=Window{3c u0 com.google.android.gms/"
             "com.google.android.gms.common.account.AccountPickerActivity}\n")


def node(text, bounds, package="com.google.android.gms"):
    return f'<node index="0" text="{text}" package="{package}" class="android.widget.TextView" bounds="{bounds}" />'


def hierarchy(*nodes):
    return "<?xml version='1.0' encoding='UTF-8' standalone='yes' ?><hierarchy rotation=\"0\">" + "".join(nodes) + \
        "</hierarchy>"


class Chooser(unittest.TestCase):
    def test_googles_window_in_front(self):
        self.assertTrue(ports_module.chooser_window(GMS_FOCUS))
        self.assertFalse(ports_module.chooser_window(
            "  mCurrentFocus=Window{1 u0 com.gear2.growslayer/com.google.firebase.MessagingUnityPlayerActivity}"))

    def test_one_account_its_name_and_address_once(self):
        found = ports_module.accounts(hierarchy(
            node("Choose an account", "[40,300][440,340]"), node("Some Player", "[120,400][400,430]"),
            node("player@example.com", "[120,430][400,460]"), node("PLAYER@example.com", "[120,600][400,630]"),
            node("Add another account", "[120,520][400,560]")))
        self.assertEqual(found, [(260, 445)])

    def test_two_accounts_and_other_apps_nodes(self):
        self.assertEqual(len(ports_module.accounts(hierarchy(
            node("a@example.com", "[0,0][10,10]"), node("b@example.com", "[0,20][10,30]")))), 2)
        self.assertEqual(ports_module.accounts(hierarchy(node("a@example.com", "[0,0][10,10]", "com.other"))), [])
        self.assertEqual(ports_module.accounts("ERROR: could not get idle state."), [])


class ChooserReading(unittest.IsolatedAsyncioTestCase):
    """2026-12-06 23:00: `adb shell uiautomator dump /dev/tty` came back
    empty; the chooser read as 0 accounts and the launch stopped all night."""

    async def chooser(self, answers):
        import importlib.util as iu
        spec = iu.spec_from_file_location("launch_ports", os.path.join(HERE, "features/ports.py"))
        module = iu.module_from_spec(spec)
        spec.loader.exec_module(module)
        calls = []

        async def adb(*args, timeout=10):
            calls.append(args)
            if args[:2] == ("shell", "dumpsys"):
                return 0, "  mCurrentFocus=Window{1 u0 com.google.android.gms/.AccountPickerActivity}"
            return answers.pop(0)
        context = types.SimpleNamespace(id="test", screenshot=None, adb=adb, analyse=None, notify=None,
                                        json=None, log=lambda *args: None)
        return await module.build(context, None).account_chooser(), calls

    async def test_an_empty_dump_is_unread_not_zero_accounts(self):
        found, calls = await self.chooser([(0, "UI hierchary dumped to: /dev/tty\n")] * 2)
        self.assertEqual(found, {"count": None, "point": None})
        self.assertEqual(calls[1][0], "exec-out")

    async def test_exec_out_reads_the_one_account(self):
        xml = ('<hierarchy><node text="someone@example.com" package="com.google.android.gms" '
               'bounds="[40,420][440,470]" /></hierarchy>')
        found, _ = await self.chooser([(0, xml)])
        self.assertEqual(found, {"count": 1, "point": (240, 445)})


class Ports:
    """Fake ports for launch.py: one screen per look ("chooser:n": Google's
    chooser listing n accounts, the game's last screen behind it)."""

    class Busy(RuntimeError):
        pass

    def __init__(self, looks, process=True):
        self.looks, self.seen, self.taps, self.alerts, self.now = list(looks), None, [], [], 0.0
        test = self

        class clock:
            monotonic = staticmethod(lambda: test.now)

            @staticmethod
            async def sleep(seconds):
                test.now += seconds

        self.clock = clock
        self.process, self.starts = process, 0

    @contextlib.asynccontextmanager
    async def leased(self, holder, reason, seconds, user=False):
        yield

    async def start_game(self):
        self.starts += 1
        return True

    async def stop_game(self, why=""):
        self.stops = getattr(self, "stops", 0) + 1
        if getattr(self, "after_stop", None) is not None:
            self.looks = list(self.after_stop)
        return True

    async def running(self):
        return self.process(self) if callable(self.process) else self.process

    async def capture(self):
        self.seen = self.looks.pop(0) if self.looks else "other"
        return (480, 1040, self.seen)

    async def crashed(self):
        return False

    async def analyse(self, fn, shot):
        return fn(shot)

    async def focus(self):
        return {"game": not self.seen or self.seen != "usb", "window":
                "com.android.systemui/com.android.systemui.usb.UsbDebuggingActivity"
                if self.seen == "usb" else "game"}

    async def focused(self):
        return not self.seen.startswith("chooser")

    async def account_chooser(self):
        if not self.seen.startswith("chooser"):
            return None
        part = self.seen.split(":")[1]
        count = None if part == "unread" else int(part)
        return {"count": count, "point": (240, 445) if count == 1 else None}

    def guarded(self, screen, move, point, verified=False):
        refusal = nav.guard(screen, move, point[0], point[1], verified=verified)
        if refusal:
            raise RuntimeError(refusal)
        self.taps.append((screen, move))

    async def tap(self, shot, screen, move, point, verified=False):
        self.guarded(screen, move, point, verified)

    async def hold(self, shot, screen, move, point, milliseconds):
        self.guarded(screen, move, point)

    async def choose_account(self, shot, point):
        self.guarded("account_chooser", "account", (point[0] / 480, point[1] / 1040), True)

    async def close_crash(self, shot):
        return False

    async def notify(self, text, priority=None):
        self.alerts.append(text)

    def spawn(self, coroutine):
        return asyncio.get_running_loop().create_task(coroutine)

    respond = staticmethod(lambda body, status=200: body)
    log = staticmethod(ports_module.python_log("slayer-legend"))
    exception = staticmethod(ports_module.exception_log(log))


def launched(looks, *, process=True, inspect=None, after_stop=None):
    """(taps, alerts, the launch's last state) for screens seen look by look
    (after_stop: the looks once the game is force-stopped)."""
    fake = Ports(looks, process)
    fake.after_stop = after_stop
    fake_screens = types.SimpleNamespace(**{name: getattr(screens, name) for name in dir(screens)
                                            if name.isupper()})
    fake_screens.classify = lambda shot: shot[2]
    fake_screens.known_name = lambda shot: None
    fake_screens.other_name = lambda shot: "unrecognised"
    built = launch.launch(fake, fake_screens, rules)

    async def run():
        await built["api"]["start"]("watchdog", False)

    asyncio.run(run())
    if inspect:
        inspect(fake)
    return fake.taps, fake.alerts, built["api"]["state"]()


for name, value in ports_module.text_ports().items():
    setattr(Ports, name, staticmethod(value))


class SignInLaunch(unittest.TestCase):
    def test_silent_process_loss_reopens_normally_then_reaches_battle(self):
        seen = []
        taps, _, state = launched(["other"] * 3 + ["battle"],
                                  process=lambda ports: ports.starts >= 2, inspect=seen.append)
        self.assertEqual(state["state"], "done")
        self.assertEqual(seen[0].starts, 2)
        self.assertEqual(taps, [])

    def test_repeated_silent_process_loss_has_only_two_reopen_attempts(self):
        seen = []
        _, _, state = launched(["other"] * 100, process=False, inspect=seen.append)
        self.assertEqual(state["state"], "blocked")
        self.assertIn("réouvertures", state["message"]["template"])
        self.assertEqual(seen[0].starts, 3)
        self.assertLessEqual(seen[0].now, rules.DEADLINE)

    def test_unknown_process_status_never_reopens_and_reports_unverified(self):
        seen = []
        _, _, state = launched(["other"] * 100, process=None, inspect=seen.append)
        self.assertEqual(state["state"], "blocked")
        self.assertIn("processus du jeu inconnu", state["message"]["template"])
        self.assertEqual(seen[0].starts, 1)
        self.assertLessEqual(seen[0].now, rules.DEADLINE)

    def test_unknown_popup_with_live_process_stopped_once_then_blocked(self):
        # Never tapped; stopped and opened again once after STUCK_RESTART
        # (the user, 2026-12-02), then blocked if it stays.
        seen = []
        taps, _, state = launched(["other"] * 1000, process=True, inspect=seen.append)
        self.assertEqual((taps, state["state"]), ([], "blocked"))
        self.assertEqual((seen[0].starts, seen[0].stops), (2, 1))

    def test_real_loading_state_can_last_over_a_minute_then_reach_battle(self):
        taps, alerts, state = launched(["save"] + ["loading"] * 25 + ["battle"])
        self.assertEqual(taps, [("save_notice", "confirm")])
        self.assertEqual((alerts, state["state"]), ([], "done"))

    def test_loading_wait_is_bounded_by_launch_deadline(self):
        seen = []
        taps, alerts, state = launched(["loading"] * 1000, inspect=seen.append)
        self.assertEqual((taps, alerts, state["state"]), ([], [], "blocked"))
        self.assertEqual((seen[0].stops, seen[0].starts), (1, 2), "stopped and opened again once")

    def test_a_launch_stuck_five_minutes_is_force_stopped_once_then_reaches_battle(self):
        # 2026-12-02: frozen on LOADING 99 % for 20 min; the user: kill it
        # after 5 min, the plugin may do it too.
        seen = []
        _, _, state = launched(["loading"] * 1000, after_stop=["loading"] * 5 + ["battle"],
                               inspect=seen.append)
        self.assertEqual(state["state"], "done")
        self.assertEqual((seen[0].stops, seen[0].starts), (1, 2))
        self.assertGreaterEqual(seen[0].now, rules.STUCK_RESTART)
        self.assertEqual(rules.STUCK_RESTART, 300)

    def test_an_unknown_screen_waits_for_the_stop_instead_of_blocking(self):
        seen = []
        _, _, state = launched(["other"] * 1000, after_stop=["battle"], inspect=seen.append)
        self.assertEqual((state["state"], seen[0].stops), ("done", 1))

    def test_the_usb_debugging_prompt_is_the_users_one_critical_alert(self):
        # 2026-12-03: another adb server's « Allow USB debugging? » over the
        # game; the launch stopped and restarted it every 10 min.
        seen = []
        taps, alerts, state = launched(["usb"] * 200, inspect=seen.append)
        self.assertEqual((taps, state["state"], getattr(seen[0], "stops", 0)), ([], "blocked", 0))
        self.assertEqual(len(alerts), 1)
        self.assertIn("Allow USB debugging", alerts[0])
        self.assertTrue(launch.usb_prompt("com.android.systemui/com.android.systemui.usb.UsbDebuggingActivity"))
        self.assertFalse(launch.usb_prompt("com.gear2.growslayer/x"))

    def test_a_quick_launch_is_never_stopped(self):
        seen = []
        launched(["loading"] * 20 + ["battle"], inspect=seen.append)
        self.assertEqual(getattr(seen[0], "stops", 0), 0)

    def test_google_then_the_one_account_then_confirm_then_battle(self):
        taps, alerts, state = launched(["sign_in", "chooser:1", "other", "save", "battle"])
        self.assertEqual(taps, [("sign_in", "google"), ("account_chooser", "account"), ("save_notice", "confirm")])
        self.assertEqual((alerts, state["state"]), ([], "done"))

    def test_an_unread_chooser_is_read_again_never_zero_accounts(self):
        # 2026-12-06 23:00: uiautomator's dump came back empty, the chooser
        # read as 0 accounts and the launch stopped for good all night.
        taps, alerts, state = launched(["sign_in", "chooser:unread", "chooser:unread", "chooser:1",
                                        "other", "save", "battle"])
        self.assertEqual(taps, [("sign_in", "google"), ("account_chooser", "account"), ("save_notice", "confirm")])
        self.assertEqual((alerts, state["state"]), ([], "done"))

    def test_the_sign_in_screen_back_is_one_alert(self):
        taps, alerts, state = launched(["sign_in"] * 12)
        self.assertEqual(taps, [("sign_in", "google")])
        self.assertEqual(state["state"], "blocked")
        self.assertEqual(len(alerts), 1)
        self.assertIn("Google sign-in failed: the sign-in screen is still there", alerts[0])

    def test_several_accounts_is_one_alert_and_no_tap(self):
        taps, alerts, state = launched(["sign_in", "chooser:2"])
        self.assertEqual(taps, [("sign_in", "google")])
        self.assertEqual((len(alerts), state["state"]), (1, "blocked"))
        self.assertIn("2 accounts", alerts[0])

    def test_no_account_listed_is_one_alert_and_no_tap(self):
        taps, alerts, _ = launched(["sign_in", "chooser:0"])
        self.assertEqual((taps, len(alerts)), ([("sign_in", "google")], 1))


if __name__ == "__main__":
    unittest.main()
