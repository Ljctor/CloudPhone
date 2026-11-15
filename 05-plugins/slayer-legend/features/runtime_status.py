"""Passive runtime registry. Getters inspect owned memory; never acquire a frame."""
import math
import re


DOMAINS = {
    'overlay': {'depends_on': ['mode_selector', 'screen', 'readers', 'rates'],
                'controls': ['goldOverlay', 'stonesOverlay'], 'checks': ['overlay rendering', 'visible values', 'mode annotation']},
    'navigation': {'depends_on': ['screen', 'mode_battle_settings', 'resources', 'progression'],
                   'controls': ['navigationDebug', 'screenIdentification', 'navigationFeedback'], 'checks': ['recognized origin', 'actual destination', 'known route', 'guarded execution']},
    'mode_selector': {'depends_on': ['mode_battle_settings'],
                      'controls': ['mode', 'defaultMode', 'mode timer'], 'checks': ['selected mode', 'timer', 'pending mode change']},
    'mode_battle_settings': {'depends_on': ['screen', 'readers', 'navigation', 'engraving'],
                             'controls': ['mode loadout', 'setup retry'], 'checks': ['stage', 'battle preset', 'soul weapon', 'engraving', 'parking']},
    'progression': {'depends_on': ['screen', 'readers', 'navigation', 'resources'],
                    'controls': ['progression display', 'visible readings refresh'], 'checks': ['last checked values', 'stale or unread values', 'refresh scheduling']},
    'capture': {'depends_on': [], 'checks': ['foreground process', 'capture age']},
    'screen': {'depends_on': ['capture'], 'checks': ['screen identity', 'overlays', 'recognition age']},
    'readers': {'depends_on': ['screen'], 'checks': ['queued readers', 'last reader outcomes']},
    'resources': {'depends_on': ['navigation', 'readers'], 'controls': ['resource display', 'resource refresh circuit'], 'checks': ['resource coverage', 'last completed visit']},
    'rates': {'depends_on': ['readers', 'resources', 'mode_battle_settings'], 'checks': ['comparable readings']},
    'watchdog': {'depends_on': ['mode_battle_settings', 'screen', 'navigation'], 'checks': ['blockers', 'repair intention']},
    'launch': {'depends_on': ['capture'], 'checks': ['launch result']},
    'mine': {'depends_on': ['navigation', 'screen'], 'checks': ['mine entry', 'floor', 'timer']},
    'engraving': {'depends_on': ['readers', 'navigation'], 'checks': ['pending recovery', 'last weapon result']},
}


def runtime_status(ports, sources):
    clients = {}

    def snapshot(client_id=''):
        now = ports.clock.wall()
        modules = []
        for name, getter in sources:
            try:
                item = {**DOMAINS.get(name, {}), 'refreshable': False, **dict(getter() or {})}
                client = clients.get((name, client_id))
                if client is not None:
                    item['client'] = dict(client)
                    if name == 'mode_selector':
                        item.update(state=client['state'], at=client['at'], reason=None)
                    if name == 'overlay':
                        item.update(state=client['state'], at=client['at'],
                                    reason='browser render report; game values verified separately')
                if name == 'resources':
                    quantities = item.get('quantities') or []
                    overdue = [quantity for quantity in quantities
                               if not quantity.get('verified') or not isinstance(quantity.get('at'), (int, float))
                               or now - quantity['at'] > 300]
                    item['due_count'] = len(overdue)
                    item['refresh_needed'] = bool(item.get('missing') or overdue)
                at = item.get('at')
                dated = isinstance(at, (int, float)) and not isinstance(at, bool) and math.isfinite(at)
                item.update(id=name, at=at if dated else None,
                            age_seconds=max(0, now - at) if dated else None)
                item['stale'] = now - at > item.pop('fresh_for', 30) if dated else None
                modules.append(item)
            except Exception:
                # Exception strings may contain private paths or transport endpoints.
                modules.append({**DOMAINS.get(name, {}), 'refreshable': False, 'id': name, 'state': 'error', 'reason': 'status unavailable',
                                'at': None, 'age_seconds': None, 'stale': None})
        return {'at': now, 'modules': modules}

    async def get(_request):
        client = getattr(_request, 'query', {}).get('client', '')
        return ports.respond(snapshot(client if isinstance(client, str) and len(client) <= 64 else ''))

    async def report(request):
        try:
            body = await request.json()
        except (ValueError, TypeError, AttributeError):
            body = None
        if not isinstance(body, dict) or set(body) not in ({'module', 'state', 'at'}, {'module', 'state', 'at', 'client'}):
            return ports.respond({'error': 'invalid runtime report'}, status=400)
        name, state, at = body['module'], body['state'], body['at']
        client = body.get('client', '')
        if (not isinstance(name, str) or name not in ('overlay', 'mode_selector')
                or not isinstance(client, str) or not re.fullmatch(r'[A-Za-z0-9_-]{0,64}', client)
                or not isinstance(state, str) or state not in ('rendered', 'hidden', 'waiting', 'error', 'unknown', 'selected')
                or not isinstance(at, (float, int)) or isinstance(at, bool) or not math.isfinite(at)):
            return ports.respond({'error': 'invalid runtime report'}, status=400)
        # Reception time does not certify a recent browser render. Preserve its
        # own timestamp and reject impossible/old observations instead.
        now = ports.clock.wall()
        if abs(now - at) > 300:
            return ports.respond({'error': 'expired runtime report'}, status=400)
        if len(clients) >= 64 and (name, client) not in clients:
            clients.pop(min(clients, key=lambda key: clients[key]['received_at']))
        clients[name, client] = {'state': state, 'at': at, 'received_at': now}
        return ports.respond({'accepted': True})

    return {'routes': [('GET', '/runtime', get), ('POST', '/runtime/client', report)],
            'api': {'state': snapshot}}


def observation_sources(pipeline, producer):
    def capture():
        data = producer.telemetry()
        blind = data.get('blind_seconds') or 0
        return {'state': 'error' if blind >= 10 or data.get('health') == 'error' else 'observing' if data.get('foreground') else 'waiting',
                'activity': 'foreground capture' if data.get('foreground') else 'game not confirmed in foreground',
                'at': data.get('at'), 'fresh_for': 10, 'health': data}

    def detector():
        scan = pipeline.scan_summary() or {}
        metrics = pipeline.telemetry()
        overlays = set(scan.get('overlays') or ())
        unknown = scan.get('screen') in ('unknown', 'other') or 'panel' in overlays and not overlays - {'panel', 'better_weapon_toast'}
        tree = getattr(getattr(pipeline.registry, 'screens', None), 'TREE', {})
        def name(key):
            return tree.get(key, {}).get('name', {'battle': 'Battle'}.get(key, key))
        return {'state': 'unknown' if unknown else 'observed' if scan else 'waiting', 'at': scan.get('at'),
                'reason_t': {'template': 'Écran non reconnu', 'params': {}} if unknown else None,
                'activity': ' + '.join(name(key) for key in [scan.get('screen', 'unknown'), *scan.get('overlays', [])]),
                'fresh_for': 10,
                'health': {key: metrics.get(key) for key in
                           ('detected', 'discarded', 'errors', 'detection_seconds',
                            'detection_queued', 'age_seconds')}}

    def readers():
        metrics = pipeline.telemetry()
        items = []
        for name in pipeline.registry.readers:
            metric = metrics['readers'].get(name, {})
            items.append({'name': name, 'at': metric.get('outcome_at', metric.get('at')),
                          'state': 'running' if metric.get('running') else 'queued' if metric.get('queued')
                          else metric.get('outcome', 'waiting' if not metric.get('at') else 'observed'),
                          'errors': metric.get('errors', 0)})
        return {'state': 'running' if metrics['reader_running'] else 'waiting',
                'at': max((row['at'] for row in items if row['at'] is not None), default=None), 'readers': items,
                'activity': f"{metrics['reader_running']} running · {metrics['reader_waiting']} waiting"}
    return [('capture', capture), ('screen', detector), ('readers', readers)]


def feature_source(getter):
    """Whitelist display fields; never serialize a feature's internal state wholesale."""
    def read():
        data = getter() or {}
        answer = {key: data[key] for key in (
            'state', 'result', 'tone', 'status_t', 'reason_t', 'message_t', 'intention',
            'active', 'repairing', 'blocked', 'mode', 'at', 'last_attempt', 'last_complete',
            'setup_checklist', 'supervised_verified', 'steps', 'verified_setup', 'activity',
            'reason', 'status', 'level', 'pending', 'stale', 'due', 'refresh_needed',
            'controls', 'checks', 'depends_on', 'refreshable', 'refresh_path', 'items', 'summary',
            'due_count', 'unsupported_count', 'fresh_for', 'audit_at', 'last_checked', 'next_at',
            'observation') if key in data}
        for key in ('target', 'target_revision'):
            if key in data:
                answer[key] = data[key]
        if 'state' not in answer:
            answer['state'] = ('error' if data.get('blocked') or data.get('level') == 'error'
                               else 'active' if data.get('active') or data.get('repairing')
                               else data.get('result', 'waiting'))
        return answer
    return read


def navigation_source(mode, execution=lambda: {}):
    def read():
        selected = mode()
        intention = selected.get('intention') or {}
        progress = execution() or {}
        if progress.get('mode') != selected.get('mode') or selected.get('target_revision') and progress.get('revision') != selected['target_revision']:
            progress = {}
        phase = ('active' if progress.get('result') == 'running' else
                 'blocked' if selected.get('tone') == 'error' and progress.get('result') == 'failed' else
                 'waiting' if intention and progress.get('result') in ('failed', 'interrupted') else
                 'active' if intention else 'idle')
        return {'state': phase,
                'execution': {key: progress[key] for key in ('active', 'steps', 'result', 'at') if key in progress},
                'activity': intention.get('kind'), 'destination': intention.get('destination'),
                'route_known': intention.get('route_known') is True,
                'reason_t': progress.get('reason_t') if phase in ('blocked', 'waiting') else None,
                'reason': 'route unknown' if intention and intention.get('route_known') is not True else None,
                'at': intention.get('at') or progress.get('updated_at')}
    return read


def engraving_source(getter, mode=lambda: {}):
    def read():
        data = getter() or {}
        last = data.get('last') or {}
        recovery = data.get('recovery') or {}
        target = (mode().get('target') or {}).get('soul_weapon') or {}
        matches = not target or (target.get('id') == recovery.get('weapon_id') and target.get('variant') == recovery.get('variant'))
        checked = matches and recovery.get('verified') and recovery.get('locks_verified') and recovery.get('completion_verified') and not recovery.get('required')
        return {'state': 'off' if data.get('engraving') != 'real' else
                'checked' if checked else 'running' if recovery.get('phase') in ('applying', 'recovering') else
                'blocked' if recovery.get('phase') == 'failed' else 'pending' if target or recovery else 'waiting',
                'at': recovery.get('at'), 'fresh_for': 300,
                'activity': data.get('direction'), 'reason_t': last.get('engraving_t'),
                'reason': 'last weapon result: ' + last['result'] if last.get('result') else None}
    return read


def overlay_source():
    return {'state': 'unknown', 'reason': 'no browser render report',
            'activity': 'rendering and displayed values unverified'}


def selector_source(mode):
    def read():
        data = mode() or {}
        return {'state': 'selected' if data.get('mode') else 'unknown', 'mode': data.get('mode'),
                'activity': data.get('mode'), 'reason': 'browser selector rendering unverified',
                'until': data.get('until'), 'pending': data.get('state') in ('moving', 'waiting')}
    return read


def battle_settings_source(mode, execution):
    def read():
        data = feature_source(mode)()
        progress = execution() or {}
        if progress.get('mode') != data.get('mode') or data.get('target_revision') and progress.get('revision') != data['target_revision']:
            progress = {}
        data['execution'] = {key: progress[key] for key in ('active', 'steps', 'result', 'at') if key in progress}
        target = data.get('target')
        if isinstance(target, dict):
            data['target'] = {key: target[key] for key in ('stage', 'preset', 'soul_weapon') if key in target}
        checklist = data.get('setup_checklist') or {}
        if isinstance(checklist, dict):
            data['completed'] = checklist.get('done')
            data['total'] = checklist.get('total')
            data['current'] = checklist.get('current')
            data['at'] = checklist.get('at')
        if not data.get('steps') and not data.get('setup_checklist'):
            data['steps'] = progress.get('steps', [])
        return data
    return read


def resource_source(getter, facts=lambda: {}, fields=()):
    def read():
        owned = getter() or {}
        data = feature_source(lambda: owned)()
        observed = facts()
        data['quantities'] = [{'field': field, 'value': observed.get(field, {}).get('value'),
                               'at': observed.get(field, {}).get('seen'),
                               'verified': observed.get(field, {}).get('verified') is True}
                              for field in fields]
        data.update(missing=list(owned.get('missing') or []),
                    refreshable=owned.get('enabled', True),
                    reads=dict(owned.get('read') or {}), next_at=owned.get('next_at'),
                    coverage_complete=owned.get('coverage_complete') is True,
                    refresh_needed=bool(owned.get('missing')),
                    at=max((at for at in [owned.get('last_complete'), owned.get('last_attempt'),
                                          *(row.get('at') for row in data['quantities'])] if isinstance(at, (float, int))), default=None),
                    fresh_for=300,
                    activity='resource visit active' if owned.get('active') else
                    'scheduled circuit' if owned.get('supervised_verified') else 'first supervised circuit unverified')
        if owned.get('enabled') is False:
            data['state'] = 'off'
        return data
    return read
