"""Progression freshness owner: audit dates, request calibrated reads, defer routes.

Observing a user's play never grants control. Existing resource visits remain the
only actor for inventory routes; unsupported catalogue data stays historical.
"""
import asyncio
import copy

FIELDS = ('highest', 'weapon_l3', 'accessory_l3', 'exp')
TTL = 300
POLL = 5
RETRY = 60


def progression(ports, game, rules, historical=(), resource_refresh=None):
    saved = ports.store.saved.get('progression') or {}
    checks = dict(saved.get('checks') or {})
    active = {'task': None, 'reading': False, 'last_attempt': {}, 'last_error': None, 'audit_at': None}
    last_saved = [ports.clock.wall()]
    history = []
    for screen in historical:
        name = screen['screen']
        if not name.startswith(('character', 'companion', 'beast', 'spirit', 'familiar', 'black_orb', 'equipment', 'skill', 'soul_weapon')):
            continue
        if not screen.get('details') and not screen.get('inventory'):
            continue
        history.append({'id': 'history:' + name, 'screen': name, 'label': screen.get('label', name),
                        'source_at': (screen.get('example') or {}).get('captured'),
                        'state': 'unsupported', 'supported': False, 'historical': True})
    ports.store.register('progression', lambda: {'checks': copy.deepcopy(checks)})

    def noted(event):
        now = event['at']
        values = event['values']
        for field in FIELDS:
            source = 'stage' if field == 'highest' else field
            if source not in values:
                continue
            if now < (checks.get(field) or {}).get('at', float('-inf')):
                continue  # A delayed reader cannot overturn a newer unread check.
            checks[field] = {'at': now, 'read': values[source] is not None,
                             'value': values[source] if field == 'highest' else None}
            if values[source] is not None:
                active['last_error'] = None
        if ports.clock.wall() - last_saved[0] >= 60:
            last_saved[0] = ports.clock.wall()
            ports.store.save()

    game.get('on_read', lambda callback: None)(noted)

    def state():
        now = ports.clock.wall()
        facts = game['facts']()
        items = []
        for field in FIELDS:
            spec = rules.FIELDS.get(field, {})
            fact = facts.get(field) or {}
            check = checks.get(field) or {}
            supported = not spec.get('pending', True)
            # A stage observation refreshes a lower-bound check; it does not
            # invent a newer acquisition date for the historical maximum.
            checked_at = max(filter(lambda x: isinstance(x, (int, float)),
                                    (check.get('at'), fact.get('seen'))), default=None)
            verified = check.get('read') is True if field == 'highest' else fact.get('verified') is True
            due = not (supported and verified and checked_at is not None and 0 <= now - checked_at <= TTL)
            items.append({'id': field, 'screen': spec.get('screen'), 'label': spec.get('label', field),
                          'state': 'unsupported' if not supported else 'due' if due else 'checked',
                          'supported': supported, 'source_at': fact.get('seen'), 'checked_at': checked_at,
                          'value': fact.get('value'), 'verified': fact.get('verified') is True,
                          'lower_bound': field == 'highest'})
        items.extend(copy.deepcopy(history))
        due = [row for row in items if row['state'] != 'checked']
        calibrated = [row for row in due if row['supported']]
        unsupported = sum(not row['supported'] for row in due)
        latest = max((row['checked_at'] for row in items if row.get('checked_at') is not None), default=None)
        refresh = resource_refresh['state']() if resource_refresh else {}
        work = active['reading'] or refresh.get('active') and any(row['id'] in ('weapon_l3', 'accessory_l3') for row in calibrated)
        result = ('off' if not ports.enabled() else 'running' if work else 'error' if active['last_error']
                  else 'due' if calibrated else 'waiting' if unsupported else 'checked')
        return {'state': result, 'at': latest, 'last_checked': latest, 'audit_at': active['audit_at'],
                'due_count': len(due), 'unsupported_count': unsupported,
                'refresh_needed': bool(due), 'refreshable': ports.enabled(), 'fresh_for': TTL,
                'reason_t': active['last_error'] or (ports.t('{count} relevés restent historiques · lecteur actuel indisponible', count=unsupported) if unsupported else None), 'items': items,
                'pending': [{'field': row['id'], 'screen': row['screen'], 'state': 'waiting_screen'} for row in calibrated],
                'summary': {'checked': len(items) - len(due), 'total': len(items), 'supported_due': len(calibrated)},
                'next_at': min((active['last_attempt'].get(row['id'], 0) + RETRY for row in calibrated), default=None)}

    async def tick(force=False):
        active['audit_at'] = ports.clock.wall()
        if not ports.enabled() or active['reading']:
            return state()
        due = [row for row in state()['items'] if row['supported'] and row['state'] == 'due']
        now = ports.clock.wall()
        due = [row for row in due if force or now - active['last_attempt'].get(row['id'], 0) >= RETRY]
        if resource_refresh and resource_refresh.get('request_refresh'):
            inventory = [row['id'] for row in due if row['id'] in ('weapon_l3', 'accessory_l3')]
            if inventory:
                resource_refresh['request_refresh'](inventory)
                for field in inventory:
                    active['last_attempt'][field] = now
        view = game['view']() or {}
        if not isinstance(view.get('at'), (int, float)) or not 0 <= now - view['at'] <= POLL:
            return state()
        visible = rules.fields_of(rules.readers_for(view.get('look') or {}))
        wanted = [('stage' if row['id'] == 'highest' else row['id']) for row in due
                  if ('stage' if row['id'] == 'highest' else row['id']) in visible]
        if not wanted:
            return state()
        active['reading'] = True
        try:
            for row in due:
                if ('stage' if row['id'] == 'highest' else row['id']) in wanted:
                    active['last_attempt'][row['id']] = now
            await game['require'](wanted, max_age=0)
            active['last_error'] = None
        except asyncio.CancelledError:
            raise
        except Exception:
            active['last_error'] = ports.t('Vérification de la progression interrompue · nouvelle lecture nécessaire')
        finally:
            active['reading'] = False
        return state()

    async def loop():
        while True:
            await ports.clock.sleep(POLL)
            await tick()

    async def start(_app):
        ports.spawn(loop())

    async def get(_request):
        return ports.respond(state())

    async def request(request):
        try:
            if await request.json() != {}:
                raise ValueError()
        except (ValueError, TypeError):
            return ports.respond({'error_t': ports.t('Attendu : {expected}', expected='{}')}, status=400)
        if active['task'] is None or active['task'].done():
            active['task'] = ports.spawn(tick(force=True))
        return ports.respond({'accepted': True, **state()}, status=202)

    return {'routes': [('GET', '/progression', get), ('POST', '/progression/refresh', request)],
            'startup': [start], 'api': {'state': state, 'tick': tick}}
