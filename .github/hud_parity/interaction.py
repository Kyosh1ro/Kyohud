"""Catalogue et mesures sémantiques : interaction locale sur bureau."""
import math

from .model import Scenario, Signal


DRILL = Scenario(
    'Interaction', 'Joueur local · PlayerStandard', 'Perceuse bloquée, bureau, [V], 10 s ramenées à 8 s.',
    'player_timer():delta_time() ; le compteur de la machine ne pilote pas le geste.',
    'Relâchement : invite conservée si toujours sélectionnée ; fin de maintien ≠ réparation.',
    'Perte de la barre à mi-parcours : le cercle reprend au couple suivant sans relancer la réparation.',
    'Réparer une perceuse avec le bonus de vitesse, relâcher à mi-course puis aller au bout.')
DEPLOY = Scenario(
    'Interaction', 'Joueur local · PlayerStandard', 'Sac de soins, bureau, durée de 2 s.',
    'Temps joueur t et échéance de pose ; validité avant largeur à chaque publication.',
    'Relâchement ou échéance : retrait des deux textes et de la jauge. Fin seulement si valide.',
    'Si la barre disparaît, reprendre le cercle de pose et son état au prochain couple reçu.',
    'Commencer une pose, viser un emplacement interdit puis valide. Relâcher, recommencer et terminer.')
CHAIN = Scenario(
    'Interaction', 'Joueur local · PlayerStandard', 'Perceuse puis sac de soins sur le même HUD.',
    'Geste de 8 s, fin du fondu, pose de 2 s interrompue à mi-course puis recommencée.',
    'Aucune consigne du geste précédent ; extinction du dernier signal de fin.', DEPLOY.fallback,
    'Réparer, attendre la fin du signal, commencer une pose interdite, annuler puis poser en zone valide.')
TAP = Scenario(
    'Interaction', 'Joueur local · PlayerStandard', 'Sac de soins, mode tap, consigne affichée, seuil de 1 s.',
    'Une pose valide et une interdite : après le traitement complet des entrées à 0,99 s, 1 s et 1,01 s.',
    'Au relâchement à 1,02 s : aucune consigne ni jauge.', DEPLOY.fallback,
    'Maintenir la touche de pose au-delà du seuil sans changer de cible. Comparer les deux zones au passage '
    'de la consigne d’appui à celle de relâchement, avant la prochaine mise à jour.')
VALIDITY = ('PlayerManager:check_selected_equipment_placement_valid', 'PlayerManager:check_equipment_placement_valid',
            'PlayerStandard:_update_use_item_timers',
            'HUDManager:set_progress_timer_bar_valid', 'HUDInteraction:set_bar_valid')


def validate_frame(arm, point, frame):
    # Keep a failed observation separate from an observed invisible primitive.
    where = f'{arm} · {point}'
    if not isinstance(frame, dict):
        raise ValueError(f'{where} : relevé absent')
    for key in ('prompt', 'warning', 'bar', 'track', 'fill', 'seconds', 'icon', 'cue', 'circle', 'ring'):
        if key == 'ring' and key not in frame:
            continue  # Only present during the native completion animation.
        leaf = frame.get(key)
        if key == 'circle' and key in frame and leaf is None:
            continue
        if not isinstance(leaf, dict) or not all(type(leaf.get(k)) is bool for k in ('visible', 'readable')):
            raise ValueError(f'{where} : relevé incomplet : {key}')
        if leaf['readable']:
            bounds = [leaf.get(k) for k in ('x', 'y', 'w', 'h')]
            if key in ('prompt', 'warning', 'seconds'):
                ink = leaf.get('ink')
                if not isinstance(ink, list) or len(ink) != 4:
                    raise ValueError(f'{where} : encre absente : {key}')
                bounds.extend(ink)
            if not leaf['visible'] or not all(type(n) in (int, float) and math.isfinite(n) for n in bounds):
                raise ValueError(f'{where} : géométrie non qualifiée : {key}')
    for key, kind in (('received', dict), ('published', list), ('effects', dict), ('circles', int),
                      ('radials', int), ('cues', int), ('other_prompt', bool), ('other_warning', bool)):
        if type(frame.get(key)) is not kind:
            raise ValueError(f'{where} : relevé incomplet : {key}')


def separated(a, b):
    # read() already projects each ink origin through its ancestors. Compare
    # the drawn extents, not a full-width text widget or a container panel.
    if not (a['readable'] and b['readable']):
        return False
    aw, ah = a['ink'][2:] if 'ink' in a else (a['w'], a['h'])
    bw, bh = b['ink'][2:] if 'ink' in b else (b['w'], b['h'])
    return (a['x'] + aw <= b['x'] or b['x'] + bw <= a['x']
            or a['y'] + ah <= b['y'] or b['y'] + bh <= a['y'])


def overlaps(frame, leaf, others):
    # Missing or clipped leaves have their own checks. Record only collisions
    # between otherwise readable elements, including the native fallback.
    if not leaf['readable']:
        return []
    return [k for k in others if frame.get(k) and frame[k]['readable'] and not separated(leaf, frame[k])]


def prompt(check, key, frame, text, invalid=False, *, allow_red=False):
    label = frame['warning' if invalid else 'prompt']
    warning_rgb = [1, .3, .3]
    red = label['readable'] and label.get('rgb') == warning_rgb
    check.expect(key + '.texte', label.get('text'), text)
    check.expect(key + '.consigne lisible', label['readable'], True)
    check.expect(key + '.opacité consigne', label.get('alpha'), 1)
    check.expect(key + '.RVB', label.get('rgb'), warning_rgb if invalid or (allow_red and red) else [1, 1, 1])
    check.expect(key + '.doublon', frame['prompt' if invalid else 'warning']['visible'], False)
    check.expect(key + '.chevauchement consigne',
                 overlaps(frame, label, ('icon', 'track', 'fill', 'seconds', 'circle', 'cue', 'ring')), [])
    return red


def drill_prompt(check, frames, modded):
    for key, frame in frames.items():
        prompt(check, key, frame, 'RÉPARER [V]')


def tap(check, frames, modded):
    for key, frame in frames.items():
        invalid = key in ('fallback.invalid', 'fallback.handoff')
        if invalid:
            check.expect(key + '.id', frame['received']['text_id'], 'hud_int_release_cancel')
        prompt(check, key, frame, 'RELÂCHER [H]', invalid)


def warning(check, frames, modded):
    for key, frame in frames.items():
        opening = key in ('deploy.start', 'deploy.restart', 'invalid_end.start')
        invalid = key in ('deploy.invalid', 'deploy.bad_again', 'disabled.invalid', 'invalid_end.invalid')
        order = ['open', 'prompt'] if opening or key == 'disabled.invalid' else []
        if not opening:
            order.extend(('validity', 'width'))
        check.expect(key + '.ordre', frame['published'], order)
        if opening:
            check.expect(key + '.ancienne validité', 'valid' in frame['received'], False)
        else:
            check.expect(key + '.valid', frame['received']['valid'], not invalid)
        if invalid:
            check.expect(key + '.id', frame['received']['text_id'], 'hud_deploy_valid_help')
        prompt(check, key, frame, 'POSE IMPOSSIBLE' if invalid else 'POSER SOINS', invalid)


def distinct_rgb(a, b):
    # Ignore changes inside M._paint's own per-channel tolerance. This is a
    # numerical control, not a perceptual threshold or a test of Diesel pixels.
    return (isinstance(a, list) and isinstance(b, list) and len(a) == len(b) == 3
            and all(type(c) in (int, float) and 0 <= c <= 1 for c in a + b)
            and any(abs(x - y) >= .005 for x, y in zip(a, b)))


def verify_fill(check, key, track, fill):
    check.expect(key + '.alignement', [fill.get(k) for k in ('x', 'y', 'h')],
                 [track.get(k) for k in ('x', 'y', 'h')])
    check.expect(key + '.couleurs distinctes', distinct_rgb(fill.get('rgb'), track.get('rgb')), True)


def half_style(check, key, frame, modded, valid):
    data = frame['received']
    check.expect(key + '.valid', data['valid'], valid)
    check.expect(key + '.temps', [data['current'], data['total']], [1, 2])
    if modded:
        track, fill = frame['track'], frame['fill']
        check.expect(key + '.jauge', track['readable'] and fill['readable'], True)
        check.expect(key + '.cercle', frame['radials'], 0)
        check.expect(key + '.ratio', fill_ratio(track, fill), .5)
        check.expect(key + '.opacités', [track.get('alpha'), fill.get('alpha')], [1, 1])
        verify_fill(check, key, track, fill)
        # A corrupt action icon or a changed timer is not a validity cue.
        style = {name: frame[name].get('rgb') for name in ('track', 'fill') if frame[name]['readable']}
        check.observe(key + '.aspect', style)
        return style
    circle = frame['circle'] or {}
    check.expect(key + '.cercle', circle.get('readable'), True)
    check.expect(key + '.opacité cercle', circle.get('alpha'), 1)
    check.expect(key + '.ratio', circle.get('ratio'), .5)
    texture = circle.get('texture')
    check.expect(key + '.image', texture, 'guis/textures/pd2/hud_progress_' + ('active' if valid else 'invalid'))
    return {'circle': texture}


def changed(a, b):
    # Disappearance of a component is not a validity cue.
    return any(a[name] != b[name] if name == 'circle' else distinct_rgb(a[name], b[name])
               for name in a.keys() & b.keys())


def gauge(check, frames, modded):
    # Same time, A → B → A. Prompt differentiation is a separate contract.
    good, bad, restored = [half_style(check, key, frame, modded, key != 'deploy.invalid')
                           for key, frame in frames.items()]
    check.expect('deploy.invalid · repère propre à la jauge', changed(good, bad), True)
    check.expect('deploy.restored · retour au rendu initial', good == restored, True)


def threshold(check, frames, modded):
    # The input handler runs AFTER width. Its second show_interact can replace
    # the warning in the very same update. Compare what survives both writers.
    styles = {}
    red_at_threshold = False
    for key, frame in frames.items():
        name, phase = key.split('.')
        invalid = name == 'tap_bad'
        if phase == 'cancel':
            retired(check, key, frame)
            continue
        if phase == 'at':
            check.expect(key + '.ordre', frame['published'], ['validity', 'width', 'prompt'])
            styles[name] = half_style(check, key, frame, modded, not invalid)
            if invalid:
                check.expect(key + '.id reçu', frame['received']['text_id'], 'hud_int_press_cancel')
        elif phase != 'start':
            check.expect(key + '.valid', frame['received']['valid'], not invalid)
        # At the boundary, accept a readable red release instruction OR a
        # distinguishable gauge. Do not prescribe which replacement to use.
        boundary = invalid and phase == 'at' and modded
        warning = (invalid and phase in ('before', 'after')) or (boundary and frame['warning']['visible'])
        text = 'APPUYER [H]' if phase in ('start', 'before') else 'RELÂCHER [H]'
        red = prompt(check, key, frame, text, warning, allow_red=boundary)
        if boundary:
            red_at_threshold = red
    distinct = changed(styles['tap_good'], styles['tap_bad']) or red_at_threshold
    check.expect('tap_bad.at · indication de pose interdite au seuil', distinct, True)


# Independent oracles for every sample where KyoHUD should own the strip.
# No renderer rounding code and no selection based on what happened to render.
DRILL_POSITIONS = {
    'drill.start': (0, 8, '8,0 s'),
    **dict.fromkeys(('drill.half', 'drill_release.half', 'drill_cancel.half', 'drill_refused.start',
                     'chain.drill'), (4, 8, '4,0 s')),
    'drill.last': (7.95, 8, '0,1 s'),
}
DEPLOY_POSITIONS = {
    **dict.fromkeys(('deploy.start', 'deploy.restart', 'chain.start', 'chain.restart', 'invalid_end.start',
                     'fallback.start', 'fallback.next', 'tap_good.start', 'tap_bad.start'), (0, 2, '2,0 s')),
    **dict.fromkeys(('tap_good.before', 'tap_bad.before'), (.99, 2, '1,1 s')),
    **dict.fromkeys(('deploy.valid', 'deploy.invalid', 'deploy.restored', 'chain.invalid', 'disabled.invalid',
                     'invalid_end.invalid', 'fallback.invalid', 'tap_good.at', 'tap_bad.at'), (1, 2, '1,0 s')),
    **dict.fromkeys(('tap_good.after', 'tap_bad.after'), (1.01, 2, '1,0 s')),
    'deploy.bad_again': (1.25, 2, '0,8 s'),
    'deploy.progress': (1.5, 2, '0,5 s'),
}
POSITIONS = DRILL_POSITIONS | DEPLOY_POSITIONS


def fill_ratio(track, fill):
    if track.get('w') and 'w' in fill:
        return round(fill['w'] / track['w'], 6)
    return None


def sole_channel(check, key, frame):
    check.expect(key + '.autre canal', [frame['other_prompt'], frame['other_warning']], [False, False])


def progress(check, frames, modded):
    for key, frame in frames.items():
        sole_channel(check, key, frame)
        current, total, seconds = POSITIONS[key]
        data = frame['received']
        elapsed = data['current']
        # Subtracting the start time at 10.99 s leaves a fractional residue.
        if type(elapsed) is float:
            elapsed = round(elapsed, 6)
        check.expect(key + '.temps', [elapsed, data['total']], [current, total])
        check.expect(key + '.signal de fin', frame['cues'], 0)
        check.expect(key + '.cercles visibles', frame['radials'], int(not modded))
        check.expect(key + '.barre', frame['bar']['readable'], modded)
        if modded:
            track, fill, timer = frame['track'], frame['fill'], frame['seconds']
            check.expect(key + '.piste', track['readable'], True)
            check.expect(key + '.encre', timer['readable'], True)
            check.expect(key + '.chrono', timer.get('text'), seconds)
            check.expect(key + '.chrono hors piste', separated(timer, track), True)
            check.expect(key + '.opacités', [p.get('alpha') for p in (track, fill, timer)], [1, 1, 1])
            check.expect(key + '.remplissage', fill['readable'], current > 0)
            verify_fill(check, key, track, fill)
            ratio = fill_ratio(track, fill)
        else:
            circle = frame['circle'] or {}
            check.expect(key + '.cercle', circle.get('readable'), True)
            check.expect(key + '.opacité cercle', circle.get('alpha'), 1)
            ratio = circle.get('ratio')
        check.expect(key + '.ratio', round(ratio, 6) if ratio is not None else None, current / total)


def icon_art(check, key, icon, drill):
    check.expect(key + '.opacité icône', icon.get('alpha'), 1)
    path, x = ('hud_pickups', 0) if drill else ('equipment', 96)
    check.expect(key + '.atlas', icon.get('texture'), 'guis/textures/pd2/' + path)
    check.expect(key + '.découpe', icon.get('crop'), [x, 0, 32, 32])


def icons(check, frames, modded):
    for key, frame in frames.items():
        icon = frame['icon']
        check.expect(key + '.icône', icon['readable'], modded)
        if modded:
            icon_art(check, key, icon, key in DRILL_POSITIONS)
            check.expect(key + '.chevauchement icône', overlaps(frame, icon, ('track', 'fill', 'seconds')), [])
        else:
            check.expect(key + '.consignes', sum(int(frame[n]['readable']) for n in ('prompt', 'warning')), 1)


def one_writer(check, key, frame, owned, circles):
    sole_channel(check, key, frame)
    check.expect(key + '.barre', frame['bar']['visible'], owned)
    check.expect(key + '.cercles créés', frame['circles'], circles)
    check.expect(key + '.cercles visibles', frame['radials'], int(not owned))
    check.expect(key + '.signal de fin', frame['cues'], 0)
    indicator = frame['track'] if owned else frame['circle']
    check.expect(key + '.lisible', (indicator or {}).get('readable'), True)
    check.expect(key + '.opacité indicateur', (indicator or {}).get('alpha'), 1)


def retired(check, key, frame, cues=0):
    sole_channel(check, key, frame)
    check.expect(key + '.barre', frame['bar']['visible'], False)
    check.expect(key + '.cercles visibles', frame['radials'], 0)
    check.expect(key + '.signal de fin', frame['cues'], cues)
    check.expect(key + '.alerte', frame['warning']['visible'], False)
    remaining = key.startswith(('drill_release.', 'drill_refused.', 'drill_cancel.'))
    check.expect(key + '.invite', frame['prompt']['visible'], remaining)
    if remaining:
        prompt(check, key, frame, 'RÉPARER [V]')


def cancel(check, frames, modded):
    (before, live), (after, end) = frames.items()
    one_writer(check, before, live, modded, int(not modded))
    if before.endswith(('invalid', 'bad_again')):
        prompt(check, before, live, 'POSE IMPOSSIBLE', True)
    retired(check, after, end)
    check.expect(after + '.annulation', end['effects']['peers'], [[True, live['received']['total'], False], [False, 0, False]])
    check.expect(after + '.demande de pose', end['effects']['uses'], int(after == 'invalid_end.done'))


def handoff(check, frames, modded):
    first = next(iter(frames))
    for key, frame in frames.items():
        if key.endswith('.cancel'):
            retired(check, key, frame)
            continue
        if key == first or key == 'fallback.next':
            previous = int(key == 'fallback.next')
            one_writer(check, key, frame, modded, previous + int(not modded))
            continue
        one_writer(check, key, frame, False, 1)
        circle = frame['circle'] or {}
        ratio = {'drill_cancel.handoff': .5625, 'fallback.handoff': .625, 'disabled.off': .5}.get(key, .75)
        invalid = key in ('disabled.off', 'fallback.handoff')
        check.expect(key + '.ratio', circle.get('ratio'), ratio)
        check.expect(key + '.image', circle.get('texture'),
                     'guis/textures/pd2/hud_progress_' + ('invalid' if invalid else 'active'))
        if key.startswith('disabled.'):
            prompt(check, key, frame, 'POSE IMPOSSIBLE' if invalid else 'POSER SOINS', invalid)
        elif key == 'drill_cancel.handoff':
            prompt(check, key, frame, 'RÉPARER [V]')


def finish(check, frames, modded):
    start = next(iter(frames))
    live = frames[start]
    one_writer(check, start, live, modded, 0 if modded else (2 if start == 'deploy.progress' else 1))
    for key, frame in list(frames.items())[1:]:
        phase = key.split('.')[1]
        retired(check, key, frame, int(phase != 'gone'))
        if key == 'drill_refused.done':
            check.expect(key + '.demandes', frame['effects']['requests'], 1)
            check.expect(key + '.séquences', frame['effects']['sequences'], 0)
        if phase != 'gone':
            cue = frame['cue']
            check.expect(key + '.lisible', cue['readable'], True)
            check.expect(key + '.opacité', cue.get('alpha'), 1 if phase == 'done' else .5)
            if modded:
                for field in ('x', 'y', 'w', 'h'):
                    check.expect(key + '.' + field, cue.get(field), live['track'].get(field))
                check.expect(key + '.bleu', cue.get('rgb'), [.35, .7, .95])
            else:
                check.expect(key + '.anneau', frame.get('ring', {}).get('readable'), True)
                if phase == 'fade':
                    check.expect(key + '.expansion', cue['w'] > frames[key.replace('.fade', '.done')]['cue']['w'], True)


def chain(check, frames, modded):
    for key, frame in frames.items():
        if key in ('chain.clear', 'chain.cancel', 'chain.done', 'chain.gone'):
            retired(check, key, frame, int(key == 'chain.done'))
            if key == 'chain.done':
                check.expect(key + '.fin lisible', frame['cue']['readable'], True)
            continue
        drill, bad = key == 'chain.drill', key == 'chain.invalid'
        n = 1 if drill else (3 if key == 'chain.restart' else 2)
        one_writer(check, key, frame, modded, 0 if modded else n)
        prompt(check, key, frame, 'RÉPARER [V]' if drill else ('POSE IMPOSSIBLE' if bad else 'POSER SOINS'), bad)
        if modded:
            check.expect(key + '.icône', frame['icon']['readable'], True)
            icon_art(check, key, frame['icon'], drill)
    end = frames['chain.gone']['effects']
    check.expect('chain.gone.demandes', [end['requests'], end['uses']], [1, 1])
    check.expect('chain.gone.sync', end['peers'], [[True, 8, False], [False, 0, True], [True, 2, False],
                                                [False, 0, False], [True, 2, False], [False, 0, True]])


def audio(check, frames, modded):
    for key, frame in frames.items():
        sounds = ['bar_drill_fix']
        if not key.endswith(('start', 'half')):
            sounds.append('bar_drill_fix_cancel')
        if key in ('drill.done', 'drill.gone'):
            sounds.append('bar_drill_fix_finished')
        check.expect(key + '.sons', frame['effects']['sounds'], sounds)


def drill_events(check, frames, modded):
    for key, frame in frames.items():
        e = frame['effects']
        done = key.endswith(('.done', '.gone'))
        end = done or key.endswith('.cancel')
        check.expect(key + '.animation', e['animation'], [True, False] if end else [True])
        check.expect(key + '.sync', e['peers'], [[True, 8, False]] + ([[False, 0, done]] if end else []))
        check.expect(key + '.id', e['ids'], ['drill_jammed'] * (2 if end else 1))
        check.expect(key + '.sync_interacted', e['interacted'], int(done and key.startswith('drill.')))
        check.expect(key + '.départ/demande/séquence/déblocage',
                     [e['starts'], e['requests'], e['sequences'], e['unjams']],
                     [1, int(done), int(done and key.startswith('drill.')), 0])


def deploy_events(check, frames, modded):
    for key, frame in frames.items():
        e = frame['effects']
        success = key in ('deploy.done', 'deploy.gone')
        ended = key.endswith(('.done', '.gone', '.cancel'))
        start = [True, 2, False]
        sync = [start, [False, 0, False]] if success else []
        sync.append(start)
        if ended:
            sync.append([False, 0, success])
        check.expect(key + '.sync', e['peers'], sync)
        check.expect(key + '.id', e['ids'], ['doctor_bag' if on else '' for on, _, _ in sync])
        check.expect(key + '.demandes/arrêts', [e['uses'], e['stops']],
                     [int(success or key == 'invalid_end.done'), int(success) + int(ended)])


DRILL_WIDTH = ('InteractionTweakData:init/drill_jammed', 'BaseInteractionExt:_get_timer',
               'PlayerStandard:_start_action_interact', 'PlayerStandard:_update_interaction_timers',
               'HUDManager:set_interaction_bar_width', 'HUDInteraction:set_interaction_bar_width',
               'CircleBitmapGuiObject:set_current')
DEPLOY_WIDTH = ('EquipmentsTweakData:init/doctor_bag', 'PlayerManager:selected_equipment_deploy_timer',
                'PlayerStandard:_start_action_use_item', 'PlayerStandard:_update_use_item_timers',
                'HUDManager:set_progress_timer_bar_width', 'HUDInteraction:set_interaction_bar_width',
                'CircleBitmapGuiObject:set_current')
DRILL_END = ('PlayerStandard:_interupt_action_interact', 'HUDManager:hide_interaction_bar',
             'HUDInteraction:hide_interaction_bar')
DEPLOY_END = ('PlayerStandard:_interupt_action_use_item', 'HUDManager:hide_progress_timer_bar',
              'HUDInteraction:hide_interaction_bar', 'HUDInteraction:remove_interact')
ANIMATION = ('HUDInteraction:_animate_interaction_complete',)
HANDOFF_TEST = 'test_single_writer_on_handoff_disable_and_recovery'
END_TEST = 'test_retirement_requires_preceding_writer_and_no_ghost'
EVENT_TEST = 'test_replayed_sounds_requests_and_sync_are_not_silent_successes'
PAINT_TEST = 'test_progress_checks_visible_extent_ink_and_icon_not_just_tuple'
SIGNALS = (
    Signal('drill.prompt', 'Consigne et touche', 'P1', DRILL,
           ('BaseInteractionExt:update_show_interact', 'LocalizationManager:btn_macro',
            'HUDManager:show_interact', 'HUDInteraction:show_interact'),
           'Invite sans override → M._paint', 'interact_text',
           'La touche remappée reste lisible de la première présentation au dernier dixième.',
           tuple(DRILL_POSITIONS), drill_prompt, PAINT_TEST, 'native'),
    Signal('drill.progress', 'Durée modifiée et dernier dixième', 'P1', DRILL, DRILL_WIDTH,
           'show → width → M._paint', 'track, fill et seconds',
           '0 / 8, 4 / 8 puis 7,95 / 8 : jamais zéro seconde avant la fin.',
           tuple(DRILL_POSITIONS), progress, PAINT_TEST),
    Signal('interaction.chain', 'Perceuse → pose interdite → annulation → nouvelle pose', 'P1', CHAIN,
           ('PlayerStandard:_start_action_interact', 'PlayerStandard:_end_action_interact',
            'PlayerStandard:_start_action_use_item', 'PlayerStandard:_check_use_item',
            'PlayerStandard:_end_action_use_item', 'HUDManager:show_progress_timer',
            'HUDInteraction:show_interact', 'HUDInteraction:remove_interact') + VALIDITY,
           'show → M._bind_icon → hide → M._retire', 'les deux paires de consignes, icône, jauge et fin',
           'Sur le même HUD, remplacer le geste sans ancienne touche, icône, alerte ou demande en double.',
           ('chain.drill', 'chain.clear', 'chain.start', 'chain.invalid', 'chain.cancel', 'chain.restart',
            'chain.done', 'chain.gone'), chain, 'test_same_hud_switches_actions_and_forgets_the_previous_channel'),
    Signal('interaction.icons', 'Icônes de geste', 'P3', CHAIN,
           ('BaseInteractionExt:update_show_interact', 'HUDInteraction:show_interact',
            'TweakData:_init_pd2/hud_icons.equipment_drill', 'TweakData:_init_pd2/hud_icons.equipment_doctor_bag'),
           'action_art → M._bind_icon', 'icon : bitmap et découpe',
           'Ajout KyoHUD : identifier perceuse et sac de soins pendant chaque maintien, sans remplacer la consigne native.',
           tuple(POSITIONS), icons, PAINT_TEST, 'intentional'),
    Signal('deploy.progress', 'Pose : progression y compris en zone interdite', 'P1', DEPLOY, DEPLOY_WIDTH,
           'show → width → M._paint', 'track, fill et seconds',
           'La pose progresse même en zone interdite et au changement de consigne en mode tap. '
           'Une nouvelle pose repart à zéro.', tuple(DEPLOY_POSITIONS), progress, PAINT_TEST),
    Signal('deploy.tap', 'Annulation : même touche, couleur différente', 'P1', DEPLOY,
           VALIDITY + ('PlayerStandard:_show_tap_to_interact_text', 'LocalizationManager:btn_macro'),
           'validity → HUDInteraction:set_bar_valid', 'progress_timer_text / progress_timer_invalid_text',
           'Activer la consigne de relâchement : [H] reste identique ; seul le message rouge distingue la pose invalide après remplacement du cercle.',
           ('fallback.start', 'fallback.invalid', 'fallback.handoff', 'fallback.recovered', 'fallback.next'),
           tap, PAINT_TEST, 'native'),
    Signal('deploy.warning', 'Placement : avertissement et retour au libellé', 'P1', DEPLOY,
           ('PlayerStandard:_start_action_use_item', 'HUDManager:show_progress_timer_bar',
            'HUDManager:show_progress_timer', 'HUDInteraction:init', 'HUDInteraction:show_interact') + VALIDITY,
           'ouverture → consigne native → validity → HUDInteraction:set_bar_valid',
           'progress_timer_text / progress_timer_invalid_text',
           'Une seule consigne dès l’ouverture : normale blanche ou avertissement rouge. Retour au blanc '
           'en zone valide et à la nouvelle pose, sans reprendre la validité précédente.',
           ('deploy.start', 'deploy.valid', 'deploy.invalid', 'deploy.restored', 'deploy.bad_again',
            'deploy.restart', 'deploy.progress', 'invalid_end.start', 'invalid_end.invalid', 'disabled.invalid'), warning,
           'test_warning_audit_distinguishes_input_from_output', 'native'),
    Signal('deploy.threshold', 'Pose invalide au changement de consigne', 'P1', TAP,
           ('PlayerMovementState:_clbk_sett_var_changed', 'PlayerStandard:_chk_tap_to_interact_enable',
            'PlayerStandard:_check_tap_to_interact_tap', 'PlayerStandard:_update_check_actions') + VALIDITY +
           ('PlayerStandard:_check_use_item', 'PlayerStandard:_check_tap_to_interact_inputs',
            'PlayerStandard:_show_tap_to_interact_text', 'HUDManager:show_progress_timer',
            'HUDInteraction:show_interact', 'HUDInteraction:remove_interact'),
           'validity → width → nouvelle consigne native sans hook', 'jauge et consigne en fin de pas joueur',
           'Au seuil, la nouvelle consigne remplace l’avertissement. La pose interdite doit rester identifiable '
           'sans attendre le prochain pas, par la jauge ou le texte.',
           tuple(f'{scene}.{step}' for scene in ('tap_good', 'tap_bad')
                 for step in ('start', 'before', 'at', 'after', 'cancel')), threshold,
           'test_tap_threshold_observes_last_writer_not_just_the_warning_callback'),
    Signal('deploy.gauge', 'Placement : repère visuel sur la jauge', 'P2', DEPLOY,
           VALIDITY + ('CircleBitmapGuiObject:set_image',), 'validity → image_sink / M._paint',
           'Texture du cercle → teintes de la piste et du remplissage de kyohud_interaction_bar',
           'À 50 % constants : distinguer valide → invalide → valide sur la jauge elle-même. Le texte est évalué séparément.',
           ('deploy.valid', 'deploy.invalid', 'deploy.restored'), gauge,
           'test_gauge_verdict_needs_a_real_distinction_and_a_control'),
    Signal('drill.cancel', 'Relâchement sur la perceuse', 'P1', DRILL, DRILL_END,
           'hide → M._retire', 'barre, cercle, fin et interact_text',
           'À mi-parcours : seule l’invite de la perceuse encore sélectionnée reste visible.',
           ('drill_release.half', 'drill_release.cancel'), cancel, END_TEST),
    Signal('deploy.cancel', 'Annulation en zone non valide', 'P1', DEPLOY, DEPLOY_END,
           'hide → M._retire', 'barre, cercle et les deux consignes',
           'Annuler en zone interdite : aucun résidu et aucune demande de pose.',
           ('deploy.bad_again', 'deploy.cancel'), cancel, END_TEST),
    Signal('deploy.rejection', 'Maintien terminé en zone non valide', 'P1', DEPLOY,
           ('PlayerStandard:_end_action_use_item',) + DEPLOY_END,
           'hide → M._retire', 'barre, consignes, aucun trait final',
           'Tenir jusqu’au bout sur une zone interdite : la demande du jeu ne vaut pas confirmation.',
           ('invalid_end.invalid', 'invalid_end.done'), cancel, END_TEST),
    Signal('drill.end', 'Fin du maintien et extinction', 'P2', DRILL, DRILL_END + ANIMATION,
           'hide → finish → M:animate_end', 'kyohud_hold_end',
           'Choix R12 : trait bleu fixe au lieu du cercle en expansion. Opacité 1 puis 0,5 à 300 ms ; absent à 610 ms.',
           ('drill.last', 'drill.done', 'drill.fade', 'drill.gone'), finish, END_TEST, 'intentional'),
    Signal('drill.refusal', 'Refus de la réparation après maintien', 'P1', DRILL,
           ('PlayerStandard:_end_action_interact', 'ObjectInteractionManager:end_action_interact') + DRILL_END + ANIMATION,
           'hide → finish → M:animate_end', 'kyohud_hold_end et interact_text',
           'Refuser la demande finale côté objet. Le geste se termine sans annoncer une réparation ; l’invite reste.',
           ('drill_refused.start', 'drill_refused.done', 'drill_refused.gone'), finish, END_TEST),
    Signal('deploy.end', 'Fin de pose valide et extinction', 'P2', DEPLOY, DEPLOY_END + ANIMATION,
           'hide → finish → M:animate_end', 'kyohud_hold_end',
           'Même remplacement volontaire du cercle par un trait de 0,6 s, sans seconde animation.',
           ('deploy.progress', 'deploy.done', 'deploy.fade', 'deploy.gone'), finish, END_TEST, 'intentional'),
    Signal('drill.handoff', 'Repli pendant la réparation', 'P1', DRILL, DRILL_WIDTH + DRILL_END,
           'width → handoff', 'interact_text et _hud_interaction._interact_circle',
           'Perdre la barre à 4 s : un seul cercle à 4,5 / 8, puis retrait au relâchement.',
           ('drill_cancel.half', 'drill_cancel.handoff', 'drill_cancel.cancel'), handoff, HANDOFF_TEST, 'native'),
    Signal('deploy.handoff', 'Repli pendant la pose invalide', 'P1', DEPLOY, VALIDITY + DEPLOY_WIDTH,
           'width → handoff → native_validity', '_progress_timer._interact_circle et avertissement',
           'Perdre la barre à 50 % : un seul cercle invalide à 62,5 %, valide à 75 %. Reprise KyoHUD au geste suivant.',
           ('fallback.invalid', 'fallback.handoff', 'fallback.recovered', 'fallback.cancel', 'fallback.next'),
           handoff, HANDOFF_TEST, 'native'),
    Signal('deploy.option', 'Désactivation pendant la pose', 'P1', DEPLOY, VALIDITY + DEPLOY_WIDTH,
           'M:refresh_settings → handoff', '_progress_timer._interact_circle',
           'Désactiver à 50 % en pose invalide : restitution immédiate. Réactiver sans reprise intempestive.',
           ('disabled.invalid', 'disabled.off', 'disabled.on', 'disabled.cancel'), handoff, HANDOFF_TEST, 'native'),
    Signal('drill.audio', 'Départ, interruption et son final', 'P1', DRILL,
           ('InteractionTweakData:init/drill_jammed', 'BaseInteractionExt:_post_event',
            'BaseInteractionExt:interact_interupt', 'BaseInteractionExt:interact'),
           'Sans hook audio ; hide reste visuel', 'Appels player:sound():play',
           'Une seule suite de sons par geste. Le son d’interruption précède aussi la fin acceptée, pas de son final si refus.',
           ('drill.start', 'drill.half', 'drill.done', 'drill.gone', 'drill_cancel.cancel', 'drill_refused.done'),
           audio, EVENT_TEST, 'native'),
    Signal('drill.events', 'Demande de réparation et messages', 'P1', DRILL,
           ('PlayerStandard:_start_action_interact', 'PlayerStandard:_interupt_action_interact',
            'PlayerStandard:_end_action_interact', 'ObjectInteractionManager:end_action_interact',
            'UseInteractionExt:interact'),
           'Sans hook métier ; handoff ne rejoue que la présentation', 'Appels réseau, demande et séquence',
           'Pas de double départ, demande ou déblocage de la machine, y compris au repli et au refus.',
           ('drill.start', 'drill.done', 'drill.gone', 'drill_refused.done', 'drill_cancel.handoff', 'drill_cancel.cancel'),
           drill_events, EVENT_TEST, 'native'),
    Signal('deploy.events', 'Pose et messages aux pairs', 'P1', DEPLOY,
           ('PlayerStandard:_start_action_use_item', 'PlayerStandard:_interupt_action_use_item',
            'PlayerStandard:_end_action_use_item', 'PlayerManager:selected_equipment_id'),
           'Sans hook métier ; handoff ne rejoue que la présentation', 'Appels de pose, arrêts et sync_teammate_progress',
           'Un départ et un arrêt par geste terminé ; pas de pose rejouée ni de succès en zone interdite.',
           ('deploy.start', 'deploy.cancel', 'deploy.done', 'deploy.gone', 'invalid_end.start', 'invalid_end.done',
            'fallback.handoff', 'fallback.cancel', 'disabled.off', 'disabled.cancel'), deploy_events, EVENT_TEST, 'native'),
    Signal('interaction.diesel', 'Lecture en situation réelle', 'P2', DEPLOY,
           VALIDITY + ('HUDInteraction:init',), 'validity → M._paint',
           'Encre, contraste et superposition avec les autres blocs',
           'En jeu : comparer les consignes longues FR/EN, le rouge avec la même touche, le cadrage et la fluidité du fondu.',
           (), None, '', 'in_game'),
    Signal('interaction.vr', 'Interaction en réalité virtuelle', 'P3',
           Scenario('Interaction', 'Joueur local VR', 'HUDInteractionVR hors scène bureau.',
                    'Geste VR, non rejoué.', 'Fin du geste non observée.', 'Exclusion VR, aucun rendu attesté.',
                    'Tester séparément pose valide, pose refusée et relâchement avec un casque.'),
           ('HUDInteractionVR:set_bar_valid', 'HUDInteractionVR:show_interaction_bar'),
           'Garde IS_VR avant installation', 'Invite et deux cercles VR',
           'Le retour anticipé ne prouve pas la lisibilité du HUD VR.', (), None, '', 'uncovered'),
)
