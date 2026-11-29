"""Dated measured rates for an exact accepted farming target.

Only reader completions inside a newly verified farming episode count. Saved
rows are historical snapshots, not live proof; active samples never restore.
No acquisition, OCR, game input, extrapolation or polling of old rate models.
"""
import copy
import hashlib
import json
import math

FARMED = ('mpw18', 'mpw4', 'soul')
# Only these guarded automated actions change the farming configuration or
# an active engraving. Navigation, preview movement/rotation and locks do not.
MUTATIONS = {('stage_select', 'move'), ('battle_settings', 'preset'),
             ('soul_weapon', 'equip'), ('soul_weapon_engraving', 'remove_piece'),
             ('soul_weapon_engraving_preview', 'confirm')}
LABELS = {'gold': 'Gold/h', 'cubes': 'Cubes/h', 'weapon_l3': 'Gear L3/h',
          'accessory_l3': 'Gear L3/h', 'gear_l3': 'Gear L3/h',
          'soul_green': 'Green souls/h', 'soul_blue': 'Blue souls/h', 'soul_red': 'Red souls/h'}


def finite(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def long_enough(rules, field, span):
    """Whether a rate's window spans enough time to be a measurement
    (rules.RATE_MIN_SPAN: gold, else the other counters)."""
    least = getattr(rules, "RATE_MIN_SPAN", {})
    return finite(span) and span >= least.get(field, least.get("other", 0))


def target_of(part):
    if not isinstance(part, dict):
        return None
    stage, preset, weapon = part.get('stage'), part.get('preset'), part.get('soul_weapon')
    if (type(stage) is not int or stage < 1 or preset not in ('I', 'II', 'III', 'IV', 'V')
            or not isinstance(weapon, dict) or type(weapon.get('id')) is not int or weapon['id'] < 1
            or not isinstance(weapon.get('variant'), str) or not weapon['variant']):
        return None
    return {'stage': stage, 'preset': preset,
            'soul_weapon': {'id': weapon['id'], 'variant': weapon['variant']}}


def key_of(mode, target):
    # Presentation order, revision tokens and unrelated API metadata are not
    # configuration identity. The mode still separates identical loadouts.
    return hashlib.sha256(json.dumps([mode, target_of(target)], sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def rate_history(ports, rules, modes, loadouts, game, watchdog, table, screens=None, scroll=None):
    records = {}
    active = None
    generation = 0
    unavailable = 'no_verified_episode'
    tracking = {'mode': None, 'index': None, 'active': False, 'gold_scroll_active': None,
                'last_rejection': None, 'rejections': {}}

    def rejected(event, reason):
        # Each reader's last refused completion, for GET /rate-history: why a
        # counter has no rate (2026-11-29: none recorded for 18 days).
        reader, at = event.get('reader'), event.get('at')
        row = {'reader': reader, 'reason': reason, 'at': at if finite(at) else None}
        if reader in ('gold', 'souls', 'cubes', 'equipment_l3'):
            tracking['rejections'][reader] = row
        if reader == 'cubes':
            tracking['last_rejection'] = row

    def fields_for(target):
        stage = (target or {}).get('stage')
        drop = None
        if type(stage) is int and 1 <= stage <= len(table['stages']):
            drop = dict(zip(table['fields'], table['stages'][stage - 1])).get('drop')
        gear = {'W': 'weapon_l3', 'A': 'accessory_l3'}.get(drop, 'gear_l3')
        return ('gold', 'cubes', gear, 'soul_green', 'soul_blue', 'soul_red')

    saved = ports.store.saved.get('config_rate_history') or {}
    configs = saved.get('configs') if isinstance(saved, dict) else None
    for key, record in configs.items() if isinstance(configs, dict) else ():
        if not isinstance(record, dict):
            continue
        mode, target = record.get('mode'), target_of(record.get('target'))
        if (mode not in FARMED or not target or key != key_of(mode, target)
                or not isinstance(record.get('revision'), str) or not record['revision']):
            continue
        rates = {}
        stored_rates = record.get('rates')
        for field, row in stored_rates.items() if isinstance(stored_rates, dict) else ():
            if (field in fields_for(target) and isinstance(row, dict)
                    and all(finite(row.get(k)) for k in ('rate_per_hour', 'measured_at', 'window_start', 'window_end', 'span'))
                    and row.get('source') == 'observed_window' and finite(row.get('episode_since'))
                    and isinstance(row.get('revision'), str) and bool(row['revision'])
                    and (row.get('config_index') == key
                         or 'config_index' not in row and row['revision'] == record['revision'])
                    and row['rate_per_hour'] >= 0 and 0 <= row['episode_since'] <= row['window_start'] < row['window_end']
                    and row['window_end'] == row['measured_at'] <= ports.clock.wall()
                    and row['span'] == row['window_end'] - row['window_start']
                    and long_enough(rules, field, row['span'])
                    and (field != 'gold' or row.get('normalization') is None
                         or row.get('normalization') == 'gold_scroll_half_v1'
                         and type(row.get('scroll_active')) is bool)):
                rates[field] = {**copy.deepcopy(row), 'config_index': key}
        records[key] = {'mode': mode, 'target': target, 'revision': record.get('revision'), 'rates': rates}
    ports.store.register('config_rate_history', lambda: {'version': 1, 'configs': copy.deepcopy(records)})

    def input_mark():
        value = ports.last_input() if callable(getattr(ports, 'last_input', None)) else None
        return copy.deepcopy(value)

    def close(*_args, reason='episode_closed'):
        nonlocal active, generation, unavailable
        active = None
        generation += 1
        unavailable = reason

    if callable(getattr(ports, 'on_relaunch', None)):
        ports.on_relaunch(lambda *_args: close(reason='relaunch'))

    def action(event):
        if (event.get('screen'), event.get('move')) in MUTATIONS:
            close(reason='configuration_mutation')

    ports.on_action(action)

    def current():
        nonlocal unavailable
        if active is None:
            return None
        state = modes['state']()
        target = target_of(loadouts['loadout'](active['mode']))
        if (not ports.enabled() or state.get('mode') != active['mode'] or state.get('state') not in ('farming', 'moving', 'waiting')
                or state.get('hold') or state.get('mine', {}).get('enabled')
                or modes['mode_epoch']() != active['mode_epoch'] or target != active['target'] or loadouts['revision'](active['mode']) != active['revision']
                or input_mark() != active['input']):
            reason = ('disabled' if not ports.enabled() else
                      'mode_changed' if state.get('mode') != active['mode'] else
                      'mode_state_changed' if state.get('state') not in ('farming', 'moving', 'waiting') else
                      'user_hold' if state.get('hold') else
                      'mine_enabled' if state.get('mine', {}).get('enabled') else
                      'mode_epoch_changed' if modes['mode_epoch']() != active['mode_epoch'] else
                      'target_changed' if target != active['target'] else
                      'revision_changed' if loadouts['revision'](active['mode']) != active['revision'] else 'user_input')
            close(reason=reason)
        if active is not None and (state.get('state') != 'farming' or state.get('tone') != 'ok'):
            watched = watchdog['look']()
            # The periodic resource refresh (about every 5 min) only reads
            # other screens: like a check, it pauses the samples instead of
            # ending the episode (2026-11-29: it closed every one).
            refreshing = (state.get('intention') or {}).get('kind') == 'resource_refresh'
            # Our own checks show the tone "setup" (2026-11-29: the weapon
            # check every 5 min still closed the episode between symptoms).
            # Changes of target, preset, stage, input or launch close it on
            # their own; only a blocked or held mode ends it here.
            ours = state.get('state') == 'farming' and state.get('tone') == 'setup'
            checking = (state.get('state') in ('moving', 'waiting') or refreshing or ours
                        or watched.get('symptom') in ('verification_due', 'verification_overdue')
                        or watched.get('repairing') in ('loadout', 'stage_change', 'select_preset'))
            if not checking:
                close(reason='farming_not_verified')
            else:
                unavailable = 'verification_pending'
            return None  # Keep samples across a read-only check, not new reads.
        if active is not None:
            unavailable = None
        return active

    def verified(receipt):
        nonlocal active, unavailable
        mode = receipt.get('mode')
        if mode not in FARMED or receipt.get('result') != 'done':
            return
        target = target_of(loadouts['loadout'](mode))
        at = receipt.get('at')
        revision = loadouts['revision'](mode)
        state = modes['state']()
        if (not target or fields_for(target)[2] == 'gear_l3' or receipt.get('target') != target
                or receipt.get('revision', revision) != revision or not finite(at)
                or not 0 <= at <= ports.clock.wall() or not ports.enabled()
                or input_mark() is not None and input_mark().get('wall', float('inf')) > at
                or state.get('mode') != mode or state.get('state') != 'farming'
                or state.get('hold') or state.get('mine', {}).get('enabled')
                # The receipt is published from inside the repair that made
                # it: the overlay still reads "setup" then (2026-11-29: no
                # rate recorded since 11-09). Only a blocked or held mode
                # refuses it.
                or state.get('tone') not in ('ok', 'setup')):
            return
        proof = (mode, revision, at, generation)
        if active and (active['mode'] == mode and active['target'] == target
                       and active['revision'] == revision and active['input'] == input_mark()
                       and active['mode_epoch'] == modes['mode_epoch']()):
            active['proof'] = proof
            active['accept_after'] = max(active['accept_after'], at)
            return  # Renewal without an intervening mutation keeps sparse samples.
        # A changed target/session, input, launch or mutation starts empty.
        active = {'proof': proof, 'mode': mode, 'target': target, 'revision': revision,
                  'since': at, 'accept_after': at, 'input': input_mark(), 'mode_epoch': modes['mode_epoch'](),
                  'epoch': None, 'place': None,
                  'stage_receipt': None,
                  'scroll_active': None,
                  'windows': {field: rules.empty() for field in fields_for(target)}, 'last': {}}
        tracking.update(mode=mode, index=key_of(mode, target))
        unavailable = None

    modes['on_setup_verified'](verified)

    def observe_scroll(episode, event):
        observed = (False if scroll is None or screens is None else
                    scroll.rate_state(event.get('shot'), screens.look) if event.get('shot') else None)
        if observed is None or observed != episode['scroll_active']:
            episode['windows']['gold'] = rules.empty()
            episode['scroll_active'] = observed
        tracking['gold_scroll_active'] = observed
        return observed

    def stage_rejection(episode, captured):
        fact = game['facts']().get('stage')
        receipt = episode['stage_receipt']
        if receipt is not None:
            seen = receipt['seen']
            # A modal can make the next stage OCR unreadable. That is not a
            # different stage: retain this episode's actual matching reader
            # completion, without renewing its capture time or 30-second age.
            contradictory = (fact and fact.get('verified') and fact.get('source') == 'scan'
                             and fact.get('value') != episode['target']['stage']
                             and finite(fact.get('seen')) and seen <= fact['seen'] <= captured)
            if contradictory:
                return 'stage_mismatch'
            if (receipt['epoch'] == episode['epoch'] and episode['since'] <= seen <= captured
                    and captured - seen <= 30):
                return None
        if not fact:
            return 'stage_stale' if receipt is not None and captured - receipt['seen'] > 30 else 'stage_missing'
        if not fact.get('verified'):
            return 'stage_stale' if receipt is not None and captured - receipt['seen'] > 30 else 'stage_unverified'
        if fact.get('source') != 'scan':
            return 'stage_not_scan'
        if fact.get('value') != episode['target']['stage']:
            return 'stage_mismatch'
        seen = fact.get('seen')
        if not finite(seen):
            return 'stage_timestamp_invalid'
        if seen < episode['since']:
            return 'stage_before_episode'
        if seen > captured:
            return 'stage_from_newer_capture'
        return 'stage_stale' if captured - seen > 30 else None

    def completed(event):
        episode = current()
        at = event.get('at')
        if (episode is None or not finite(at) or not episode['accept_after'] < at <= ports.clock.wall()
                or type(event.get('epoch')) is not int or event['epoch'] < 0
                or event.get('reader') not in ('gold', 'souls', 'cubes', 'equipment_l3', 'battle_stage', 'badge', 'battle_settings')):
            rejected(event, unavailable if episode is None else
                     'capture_timestamp_invalid' if not finite(at) else
                     'capture_before_episode' if at <= episode['accept_after'] else
                     'capture_from_future' if at > ports.clock.wall() else 'capture_epoch_invalid')
            return
        values = event.get('values') or {}
        scroll_active = observe_scroll(episode, event)
        if event['reader'] == 'battle_stage':
            if episode['epoch'] is not None and event['epoch'] != episode['epoch']:
                close(reason='capture_epoch_changed')
                return
            if values.get('stage') is not None and values['stage'] != episode['target']['stage']:
                close(reason='observed_stage_changed')
            elif type(values.get('stage')) is int and values['stage'] == episode['target']['stage']:
                episode['epoch'] = event['epoch']
                episode['stage_receipt'] = {'value': values['stage'], 'seen': at, 'epoch': event['epoch']}
            return
        if event['reader'] in ('badge', 'battle_settings'):
            if values.get('preset') is not None and values['preset'] != episode['target']['preset']:
                close(reason='observed_preset_changed')
            return
        if episode['epoch'] is not None and event.get('epoch') != episode['epoch']:
            close(reason='capture_epoch_changed')
            rejected(event, 'capture_epoch_changed')
            return
        place = (event.get('context') or {}).get('gold_place')
        if not place or place[0] != 'battle' or not place[1]:
            rejected(event, 'capture_stage_context_missing')
            return
        stage_error = stage_rejection(episode, at)
        if stage_error:
            rejected(event, stage_error)
            return
        if episode['place'] is not None and not rules.same_place(episode['place'], place[1]):
            close(reason='capture_stage_mask_changed')
            rejected(event, 'capture_stage_mask_changed')
            return
        episode['epoch'], episode['place'] = event.get('epoch'), place[1]
        readings = {}
        if event['reader'] == 'gold':
            readings['gold'] = values.get('gold_reading')
        elif event['reader'] == 'souls':
            readings = {'soul_' + colour: value for colour, value in (values.get('souls_reading') or {}).items()
                        if colour in ('green', 'blue', 'red')}
        else:
            for field in fields_for(episode['target']):
                raw = values.get(field)
                raw = raw.get('value') if isinstance(raw, dict) else raw
                if type(raw) is int and raw >= 0:
                    readings[field] = {'value': raw, 'text': str(raw), 'step': 1, 'full': True}
        changed = False
        if event['reader'] == 'gold' and scroll_active is None:
            rejected(event, 'gold_scroll_state_unknown')
            return
        if event['reader'] == 'cubes' and 'cubes' not in readings:
            rejected(event, 'counter_unread')
        for field, reading in readings.items():
            if (not reading or not finite(reading.get('value')) or reading['value'] < 0
                    or at <= episode['last'].get(field, float('-inf'))):
                rejected(event, 'counter_unread' if not reading or not finite(reading.get('value'))
                         or reading['value'] < 0 else 'duplicate_capture')
                continue
            episode['last'][field] = at
            long = rules.WINDOW if field == 'gold' else rules.RESOURCE_WINDOW
            short = rules.SHORT if field == 'gold' else rules.RESOURCE_WINDOW
            window = rules.counted(episode['windows'][field], reading, at, long,
                                   'skip' if field.startswith('soul_') else 'restart', short=short)
            episode['windows'][field] = window
            seconds = rules.window_for(window['step'], long, short)
            rate, samples = rules.rate(window['samples'], at, seconds)
            if rate is None or not finite(rate * 3600) or len(samples) < 2 or samples[0][0] < episode['since']:
                rejected(event, 'insufficient_attributed_samples')
                continue
            if not long_enough(rules, field, samples[-1][0] - samples[0][0]):
                continue  # not yet a measurement: the window keeps filling
            key = key_of(episode['mode'], episode['target'])
            record = records.setdefault(key, {'mode': episode['mode'], 'target': episode['target'],
                                              'revision': episode['revision'], 'rates': {}})
            previous = record['rates'].get(field)
            if previous and previous['measured_at'] >= samples[-1][0]:
                continue
            record['rates'][field] = {'rate_per_hour': rate * 3600 / (2 if field == 'gold' and scroll_active else 1),
                                      'measured_at': samples[-1][0],
                                      'window_start': samples[0][0], 'window_end': samples[-1][0],
                                      'span': samples[-1][0] - samples[0][0], 'revision': episode['revision'],
                                      'config_index': key,
                                      'episode_since': episode['since'], 'capture_epoch': episode['epoch'],
                                      'source': 'observed_window',
                                      **({'normalization': 'gold_scroll_half_v1', 'scroll_active': scroll_active}
                                         if field == 'gold' else {})}
            record['revision'] = episode['revision']
            changed = True
        if changed:
            ports.store.save()

    unsubscribe = game['on_read'](completed)

    def historical_fields(target, rates):
        return [{'field': field, 'label': LABELS[field], 'rate_per_hour': None,
                 'measured_at': None, 'window_start': None, 'window_end': None,
                 'span': None, 'source': None, 'normalized': field != 'gold',
                 'normalization': None, 'scroll_active': None,
                 **copy.deepcopy(rates.get(field, {})),
                 'normalized': (field != 'gold' or rates.get(field, {}).get('normalization') == 'gold_scroll_half_v1'
                               and type(rates.get(field, {}).get('scroll_active')) is bool)}
                for field in fields_for(target)]

    def response():
        episode = current()  # Polling may invalidate an episode; it never creates data.
        configs = {}
        for mode in (*FARMED, 'free', 'mine'):
            part = loadouts['loadout'](mode) if mode in FARMED else None
            target = target_of(part)
            fields = fields_for(target)
            supported = mode in FARMED and target is not None and fields[2] != 'gear_l3'
            record = records.get(key_of(mode, target), {}) if supported else {}
            rates = record.get('rates', {})
            configs[mode] = {'mode': mode, 'supported': supported,
                             'reason': None if supported else 'mode_not_supported' if mode not in FARMED else 'configuration_incomplete',
                             'revision': loadouts['revision'](mode) if mode in FARMED else None,
                             'index': key_of(mode, target) if supported else None, 'historical': True,
                             'target': target if target is not None else copy.deepcopy(part),
                             'fields': historical_fields(target, rates)}
        history = {index: {'index': index, 'mode': record['mode'], 'target': copy.deepcopy(record['target']),
                           'revision': record['revision'], 'historical': True,
                           'fields': historical_fields(record['target'], record['rates'])}
                   for index, record in sorted(records.items())}
        return {'version': 1, 'configs': configs, 'history': history,
                'tracking': {**copy.deepcopy(tracking), 'active': episode is not None}}

    async def get(_request):
        return ports.respond(response())

    def status():
        """Inspection must not close/reset an episode merely by opening options."""
        rows = records.get(tracking.get('index'), {}).get('rates', {})
        at = max((row['measured_at'] for row in rows.values()), default=None)
        return {'state': 'off' if not ports.enabled() else 'tracking' if active is not None else 'waiting',
                'active': active is not None, 'at': at, 'fresh_for': 300,
                'mode': tracking.get('mode'), 'summary': {'measured_fields': len(rows)},
                'reason': None if active is not None else 'rates require comparable completed readings'}

    async def stop(_app):
        unsubscribe()

    return {'routes': [('GET', '/rate-history', get)], 'shutdown': [stop],
            'api': {'get': response, 'state': status}}
