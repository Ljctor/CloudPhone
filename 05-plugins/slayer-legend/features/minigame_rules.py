"""The Mini-jeu mode (the user, 2026-11-30): Slayer Legend's « Single-Log
Bridge Battle » (Guild → Mini Game, the die) in a loop. Pure: what to do on
each screen minigame.py reads.

The game's own diagram (real capture): fire → earth → wind → water → fire,
each beating the next, so the answer to an opponent is the element before it.
"""

# BEATEN_BY[x]: the element that beats x.
BEATEN_BY = {"earth": "fire", "wind": "earth", "water": "wind", "fire": "water"}
ELEMENTS = tuple(BEATEN_BY)
# Seconds between two looks during a game (the capture itself is the bound;
# the user, 2026-12-02: « diminuer le temps max de réaction »).
ROUND_LOOK = 0.02
# A human touch (the user, 2026-12-01: « un peu aléatoire dans le timing et
# la position tout en restant robuste »): each tap lands within this of the
# button's centre (fractions of the screen: 8 px and 10 px at 480x1040,
# well inside the guard's tolerance and the 80 px buttons), after a pause
# drawn in TAP_DELAY (seconds).
JITTER = (8 / 480, 10 / 1040)
# 2026-12-02: the time bar falls faster and faster and only a hit refills
# it; but never quicker than a person (the user: « la réponse minimale après
# que l'information soit visuellement dispo c'est 100ms », the most 42 %
# more): counted from the capture the answer was read on (reaction()).
REACTION = 0.100
TAP_DELAY = (REACTION, REACTION * 1.42)
# The rage: any button wins; a short burst of taps on random buttons, this
# many per look, these seconds apart (short: a tap after the rage ends
# would answer the next opponent).
FEVER_BURST = 2
FEVER_GAP = (0.06, 0.12)
# Toward 500,000 (the user, 2026-12-02: « tu peux adapter les timings »).
# Measured live: points come per hit (~110 each); the rage lasts ~8 s every
# ~25 s and every tap in it is a hit, so its bursts are as long as the rage
# has time left. Its gauge (minigame.fever_rows) has 66 yellow rows at the
# start, loses 4.4 a second and the rage ends near 31: no tap is planned
# after FEVER_END rows, with FEVER_MARGIN seconds to spare (a tap after the
# rage would answer a normal opponent at random).
FEVER_END = 33
FEVER_RATE = 4.4
FEVER_MARGIN = 0.7  # the capture itself is ~0.5 s old when read
FEVER_MOST = 14
# Never quicker than a person between two taps either (2026-12-02: 25-55 ms
# looked like a bot; the rage gave the same points either way).
FEVER_FAST_GAP = TAP_DELAY
# Seconds one « input tap » takes on the phone (measured 46-73 ms).
TAP_COST = 0.065


def fever_burst(rows):
    """How many taps the rage still has time for (0: let it end)."""
    left = (rows - FEVER_END) / FEVER_RATE - FEVER_MARGIN
    if left <= 0:
        return 0
    per_tap = TAP_COST + sum(FEVER_FAST_GAP) / 2
    return max(1, min(FEVER_MOST, int(left / per_tap)))
# The mini-boss's scroll: its elements answered in one burst (the user,
# 2026-11-30: « 4 touches à la suite »), these seconds apart. One at a time
# was too slow (real captures of 2026-12-01: ~1 s per element, the boss
# ran out with one left, then a heart went) and its retry after 1 s tapped
# an element being hit (it flashes over a second): a wrong colour. Again
# only when nothing left changed for BOSS_WAIT seconds.
BOSS_GAP = (0.30, 0.40)
# 2026-12-01 (2864d4d): at 70-120 ms the second tap came while the first
# slot was still being hit and counted against it (a wrong colour, a heart
# lost after a right scroll reading, twice in one game). A hit's pace.
BOSS_WAIT = 2.5
# The slot just hit flashes (real capture: a wind slot read as water while
# hit): a scroll reading counts once it holds this long (seconds).
STEADY = 0.12
# A screen still showing the score of the round just answered is the same
# round for this long (seconds): never answered twice (2026-11-30: answering
# twice lost hearts).
SAME_ROUND = 2.5
# 2026-12-01: at 1 s the score had not changed yet after a right answer;
# the same opponent was answered again and the tap landed on the next one
# (wind answered twice, the next was earth: a heart). Same score and same
# opponents on the log: the round just answered, for up to this long.
# Seconds between two tries while the user plays (the lease is the
# mini-game's again 0.5 s after their last touch: ports.HOLDER_PAUSE).
USER_LOOK = 0.2
# Seconds between two looks off the mini-game (getting there, waiting).
IDLE_LOOK = 2.0
# The lease for one game (seconds), released at its end; the user's touch
# still pauses it. 2026-12-01: with the rage and the mini-boss a game runs
# past 120 s (the lease expired mid-game).
LEASE_SECONDS = 600
# Getting to the mini-game from the battle screen fails after this many
# tries in a row: it stops, one alert.
ENTRY_TRIES = 3


def answer(opponent):
    """The element that beats opponent, or None for anything unknown."""
    return BEATEN_BY.get(opponent)


def jitter(point, rng):
    """point moved by a random amount within JITTER (rng: random.Random)."""
    return (point[0] + rng.uniform(-JITTER[0], JITTER[0]), point[1] + rng.uniform(-JITTER[1], JITTER[1]))


def delay(rng, bounds=TAP_DELAY):
    return rng.uniform(*bounds)


# Opponents of the same colour in a row (the user, 2026-12-01: « va plus
# vite quand c'est la même couleur que celui d'avant »): their answers in
# one burst, at most SAME_MOST, these seconds apart. Off (1) since a live
# game of 2026-12-01: 1,050 points, two of its three hearts lost right after
# a burst (the next opponent is not hit until the first has fallen).
SAME_MOST = 3
SAME_GAP = TAP_DELAY  # 2026-12-02: never under REACTION
# A heart lost keeps the screens of the last LOST_FRAMES answers, for at
# most LOST_KEPT losses per game (failures/minigame_lost_*).
LOST_FRAMES = 4
LOST_KEPT = 6
# After a burst, the opponents it answered still stand a moment: no new
# answer for this long per extra answer (seconds), never one twice.
SAME_HOLD = 0.3


def same_run(queue, opponent):
    """How many opponents in a row, from the first, have opponent's
    colour (1 when the queue does not start with it)."""
    if not queue or queue[0] != opponent:
        return 1
    run = 0
    for element in queue:
        if element != opponent or run == SAME_MOST:
            break
        run += 1
    return run


# Three by three (the user, 2026-12-02: « tu peux lire 3 par 3 pour aller
# plus vite, sauf quand un des trois a élément caché ou est mini boss »):
# the three opponents on the log all read (no « ? »; the mini-boss is its
# own screen) are answered in one burst, a person's pace apart. After a
# burst no answer until the log has emptied once (a countdown seen), at
# most SAME_ROUND: never one opponent answered twice.
QUEUE_MOST = 3
QUEUE_GAP = TAP_DELAY
# After a burst, the opponents it answered stand until hit. A new one is
# in front once the log no longer reads as what is left of the burst's
# queue (live 2026-12-02: ~0.7 s after a burst of three; waiting for the
# log to empty missed it and cost ~3 s a burst), or the score has grown by
# OWED_POINTS a hit (~110 measured), or after OWED_EACH a hit + OWED_SPARE.
OWED_EACH = 0.6
OWED_SPARE = 0.6
OWED_POINTS = 80
# The test the user asked for (2026-12-02: « calculer plutôt ton meilleur
# temps pour atteindre 20000 », « tu peux reset avec la flèche rouge »):
# at SPRINT points the game is ended by its red arrow and the time kept
# (GET /minigame "sprints"). None: whole games (2026-12-02, the user:
# « relancer le mini jeu sans t'arrêter à 20000, tente un high score »).
SPRINT = None


def burst_moves(queue, opponent):
    """The elements to tap now for the opponent in front: the three on the
    log when all three are read and the first is it, else its colour for
    each same-colour one in a row (same_run)."""
    if queue and len(queue) >= QUEUE_MOST and queue[0] == opponent:
        moves = [answer(element) for element in queue[:QUEUE_MOST]]
        if all(moves):
            return moves
    element = answer(opponent)
    return [element] * same_run(queue, opponent) if element else []


def reaction(rng, age):
    """Seconds to wait before a tap read on a capture age seconds old: a
    person's REACTION (to 42 % more), counted from when it showed."""
    return max(0.0, delay(rng) - max(0.0, age))


def leftover(queue, answered):
    """queue (read now) can still be the burst's own opponents: what is
    left of answered after some hits, the unread ones behind them."""
    if not queue:
        return True
    for hits in range(len(answered)):
        rest = answered[hits:]
        n = min(len(rest), len(queue))
        if tuple(queue[:n]) == tuple(rest[:n]):
            return True
    return False


def owed_left(owed, now, queue=None, points=None):
    """owed: (answers, monotonic time of the burst, the queue answered, the
    score then) or None; None once a new opponent is in front."""
    if not owed:
        return None
    count, at, answered, base = owed
    if now - at > count * OWED_EACH + OWED_SPARE:
        return None
    if queue is not None and answered and not leftover(queue, answered):
        return None
    if points is not None and base is not None and points >= base + count * OWED_POINTS:
        return None
    return owed


def burst_gaps(moves, rng):
    """The pauses between a burst's taps: the same button SAME_GAP apart,
    another one QUEUE_GAP apart (the finger moves)."""
    return [delay(rng, SAME_GAP if a == b else QUEUE_GAP) for a, b in zip(moves, moves[1:])]


def boss_answer(left):
    """The move for the mini-boss's first element left, or None."""
    moves = boss_answers(left)
    return moves[0] if moves else None


def boss_answers(left):
    """The moves for every element left on the scroll, in order, or ()
    when one cannot be answered."""
    if not isinstance(left, tuple) or not left:
        return ()
    moves = tuple(f"element_{answer(element)}" for element in left if answer(element))
    return moves if len(moves) == len(left) else ()


def boss_due(left, pending, now):
    """A burst is due on this scroll reading: none made yet for this boss,
    or nothing left has changed for BOSS_WAIT since (pending: (elements
    left, monotonic time of the last change)). Never on fewer left than
    before: the burst is still landing."""
    if pending is None:
        return True
    return len(left) == pending[0] and now - pending[1] >= BOSS_WAIT


def step(screen, opponent, score, last):
    """What to do now: ("tap", move) or ("wait",) or ("enter",) to get to
    the mini-game. screen: minigame.screen's; opponent: its element; score:
    minigame.score's pixels; last: (score, monotonic seconds ago) of the
    round last answered, or None."""
    if screen is None:
        return ("enter",)
    if screen == "start":
        return ("tap", "start")
    if screen == "end":
        return ("tap", "confirm")
    if screen == "fever":
        return ("fever",)
    if screen == "boss":
        return ("boss",)
    if screen == "round":
        element = answer(opponent)
        if element is None:
            return ("wait",)
        if last and last[0] == score and last[1] < SAME_ROUND:
            return ("wait",)  # last[0]: the score and the queue answered
        if last and len(last) > 2 and last[1] < last[2]:
            return ("wait",)  # a burst's opponents still falling
        return ("tap", f"element_{element}")
    return ("wait",)
