"""R13.7 — measure actual shared-space transitions, including sub-50 ms updates."""
import math

import test_hud_r12_chat as chat
from test_hud_r12_detection import interaction_sources
import test_hud_subtitles_native as subtitles
from .model import InvalidMeasurement, Scenario, Signal


PATHS = {'HUDManager': 'managers/hudmanagerpd2.lua', 'HUDChat': 'managers/hud/hudchat.lua',
         'DramaExt': 'units/dramaext.lua', 'HUDInteraction': 'managers/hud/hudinteraction.lua',
         'OverlayPresenter': '../core/lib/managers/subtitle/coresubtitlepresenter.lua',
         'SubtitleSequencePlayer': '../core/lib/managers/subtitle/coresubtitlesequenceplayer.lua'}
SOURCES = ('DramaExt:play_subtitle', 'SubtitleSequencePlayer:update', 'OverlayPresenter:show_text',
           'HUDManager:show_progress_timer_bar', 'HUDManager:show_progress_timer', 'HUDInteraction:show_interaction_bar')
EDITOR = ('HUDManager:set_chat_focus', 'HUDChat:receive_message', 'HUDChat:_on_focus', 'HUDChat:enter_text',
          'HUDChat:_loose_focus', 'HUDChat:_animate_hide_input')
LIMITS = ['Zones : chat et maintien partagent le HUD témoin ; le lecteur natif des sous-titres est rejoué '
          'à part, avec le même delta d’animation. Bras KyoHUD combiné. Les distances sont en unités HUD '
          'et les rectangles d’encre dépendent des métriques du double. Ni écran réel, ni jugement esthétique. '
          'Positions fixes : clear exclut les buffs fixes et le présentateur séparé ; la seconde ligne peut '
          'recouvrir les buffs. Le chat peut croiser les deux.']
# Both timers are published via HUDManager. Animation time is held at .16 after opening the first page.
STEPS = {
    'idle': ('', .06, 0), 'mask': ('mask()', .001, 0), 'page': ("u.drama:play_subtitle('long',5)", .003, .16),
    'due': ('', .06, 0), 'message': ('c.receive(long)', .001, 0), 'before': ('', .06, 0),
    'focus': ('assert(managers.menu:toggle_chatinput())', .001, 0), 'draft': ("c.type_text(('prêt '):rep(9))", .032, 0),
    'open': ('', .06, 0), 'closing': ("c.key('esc')", .001, 0), 'closed': ('', .25, 0),
    'return': ('', 10, 0), 'faded': ('', 1, 0),
}
CASES = {'ultra': (3440, 1440, 13), 'wide': (5120, 1440, 13), 'short': (1920, 1080, 6)}
CONTROL = '''
    hud:_create_progress_timer(s.player)
    function mask()
        hud:show_progress_timer_bar(0,1.5)
        hud:show_progress_timer({text='MASQUE [K]'})
    end
'''
OBSERVE = '''
    function c.chat_clear()
        local state=c.snapshot(true)
        assert(state and type(state.clear)=='boolean','missing chat measurement')
        assert(type(state.buff_overlap)=='boolean','missing chat / buff measurement')
        return state.clear,state.buff_overlap
    end
    function chat_state()
        local editor=c.chat._input_panel
        local ok,buff_overlap=c.chat_clear()
        local focused=c.chat:input_focus()
        local bar=kyohud.hud.runtime and bar() or nil
        local circle=hud._progress_timer._interact_circle
        local prompt=s.player.panel:child('progress_timer_text')
        local text=notice_gui.visible(prompt) and prompt:text() or ''
        return ok,not not focused,not not hud:chat_focus(),editor:alpha()>0,editor:child('input_text'):text(),
            c.output():w(),#c.chat._lines,c.output():alpha()>0,#c.wire,#c.foreign,text,
            not not (circle and notice_gui.visible(circle._circle)),not not (bar and notice_gui.visible(bar)),buff_overlap
    end
'''
PAINT = '''
    local kh,g=kyohud,notice_gui
    local first=kh._buff_views[1].panel
    function stage()
        local p,h=kh._placement,kh._buff_views
        local b,score=p.buff_box,kh._fixed_score
        local a=kh._subtitle_lane
        local first_bottom=a.t+28*(a.b-a.t)/52 -- 20-unit font and 8 padding, default fixture
        local envelope={};local count=0
        for i=1,n do
            local cell=h[i]
            if cell and g.count_in(cell.panel,'v'..i)>0 and g.visible(cell.timer) and c.ink(h.timed[i][6]) then
                count=count+1
                c.walk(cell.panel,function(leaf)
                    local ink=c.ink(leaf)
                    if ink then
                        envelope[1]=math.min(envelope[1] or ink[2],ink[2])
                        envelope[2]=math.max(envelope[2] or ink[4],ink[4])
                    end
                end)
            end
        end
        local page=sm.__player and sm.__player.__previous_subtitle
        local caption=page and shown()==page:string() and shown()~='' and native_text()==''
        local editor=c.chat._input_panel
        local reserved=p.chat and p.chat.bottom>=editor:world_y()+editor:h()
        local timer_y=h[1].timer:world_y()-kh._combat_root:world_y()
        local footer=c.check_footer(true)
        assert(type(footer)=='boolean','missing footer measurement')
        return count,h.count,first==h[1].panel,timer_y,not not p.fixed_buffs,
            n~=13 or g.count_in(first,'HP+')>0,not not caption,not not reserved,
            not not (b and b.bottom<=score.top and b.top>first_bottom and envelope[1]>first_bottom and envelope[2]<=score.top),
            score.top,score.bottom,kh._combat_root:h(),footer,g.count_in(kh._heist_score_view.panel,'+25')
    end
'''


def boot(ref, modded, size, n, *, icon=40, scale=1, style=2, wide=False, mode=2):
    if modded:
        vm = chat.dialogue_scene(size, scale, style == 1)
        vm.globals().settings.killfeed_mode = mode
        chat.crowded_combat(vm, style, icon, n, objectives=False)
        vm.globals().settings.enable_wide_chat = wide
        vm.execute('r:refresh_settings(hud);c.step(.06)')
        vm.execute(chat.FOOTER_CHECK + PAINT)
        sub = vm
    else:
        vm = chat.boot(size, scale, style == 1, wide=False, mod=False)
        vm.execute('CircleBitmapGuiObject=nil;CircleGuiObject=nil')
        vm.execute(ref.read('managers/menu/circleguiobject.lua'), name='@lib/managers/menu/circleguiobject.lua')
        vm.execute(interaction_sources() + CONTROL)
        sub = subtitles.boot(False, subtitles.fixture.game_chunks(subtitles.METHODS, subtitles.FULL),
                             size, scale, style == 1, None)
    vm.execute(OBSERVE)
    return vm, sub


def capture(vm, sub, key):
    action, dt, anim = STEPS[key]
    if action:
        (sub if key == 'page' else vm).execute(action, name='@zones/' + key)
    if vm is not sub:
        sub.globals().u.frame(dt, anim)
    vm.globals().c.step(dt, anim)
    fields = 'clear focus manager editor draft width lines output sent foreign prompt circle bar buff_overlap'
    row = dict(zip(fields.split(), vm.globals().chat_state(), strict=True))
    if vm is sub:
        fields = 'values slots retained y fixed label caption reserved between top bottom height footer totals'
        row.update(zip(fields.split(), vm.globals().stage(), strict=True))
    else:
        row['caption'] = sub.execute('''
            local page=managers.subtitle.__player and managers.subtitle.__player.__previous_subtitle
            local t=u.snapshot()
            return not not (page and t.shown==page:string() and t.lines>0 and t.copies==0)
        ''')
    return row


def replay(ref, modded):
    trace = {}
    for tag, (w, h, count) in CASES.items():
        vm, sub = boot(ref, modded, (w, h), count)
        for key in STEPS:
            trace[f'zone.{tag}.{key}'] = capture(vm, sub, key)
    return trace


def check(e, frames, modded):
    for name, row in frames.items():
        _, tag, key = name.split('.')
        focus = key in ('focus', 'draft', 'open')
        editing = focus or key == 'closing'
        incoming = key not in ('idle', 'mask', 'page', 'due')
        expected = dict(clear=True, focus=focus, manager=focus, editor=editing, draft='prêt '*9 if key in ('draft','open') else '',
                        width=300, lines=int(incoming), output=key!='faded', sent=0, foreign=0,
                        prompt='MASQUE [K]' if key!='idle' else '', circle=not modded and key!='idle',
                        bar=modded and key!='idle', caption=key not in ('idle','mask'))
        if modded:
            # Equal readings alone do not prove a visible position: even None
            # could compare equal to the initial Y throughout the sequence.
            for field in ('height', 'y', 'top', 'bottom'):
                value = row.get(field)
                if type(value) not in (int, float) or not math.isfinite(value):
                    raise InvalidMeasurement(f'{name}.{field} : nombre fini requis')
            height = row['height']
            if height <= 0:
                raise InvalidMeasurement(f'{name}.height : hauteur de référence non positive')
            e.expect(name + '.timer_in_bounds', 0 <= row['y'] < height, True)
            e.expect(name + '.score_in_bounds', 0 <= row['top'] < row['bottom'] <= height, True)
            count = CASES[tag][2]
            expected.update(values=count, slots=count, retained=True, label=True, footer=True, totals=2,
                            bottom=height-6)
            expected.update(between=True, fixed=True, y=frames['zone.' + tag + '.idle']['y'])
            if editing:
                expected.update(reserved=True)
        for field, want in expected.items():
            e.expect(name + '.' + field, row[field], want)


WITNESS = 'test_hud_parity_zones.ZoneReplay.test_native_keyboard_and_page_are_required'
SIGNALS = tuple(
    Signal('zone.' + tag, f'Buffs, dialogue et saisie · {w}×{h}', 'P1',
           Scenario('R13.7 · Zones', 'Local', f'{count} buffs temporisés, taille 40, score 65/100.',
                    'Mise à jour à 1 ms puis 32 ms ; animation du dialogue indépendante.',
                    'Échap puis fondu complet du chat, même page.', 'Chat standard et largeur native.',
                    'Mettre le masque, lancer un dialogue, recevoir un message puis saisir avant le prochain dessin.'),
           SOURCES + EDITOR, 'HUDManager, Chat, DramaExt → surfaces et emprises',
           'Consigne, page, saisie, valeurs, timers et pied du HUD',
           'Rester sous la première ligne, y compris pendant la saisie. Seconde ligne et chat peuvent recouvrir les buffs.',
           tuple(f'zone.{tag}.{key}' for key in STEPS), check, WITNESS)
    for tag, (w, h, count) in CASES.items()
)
