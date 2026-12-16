"""Crew cards keep verified equipment and heart bitmaps visible between renders."""
import unittest

from test_hud_crew_e_equipment_icons import ICON_FIXTURE, _HUMAN_201, _lua, _setup_card


SETUP = r'''
    actor = {''' + _HUMAN_201 + r''', equipment = {
        deployable = {id='ammo_bag', amount=2, name_id='ammo_bag_name'},
        cable_ties = {amount=1},
        projectile = {id='frag_grenade', amount=2, kind='throwable', name_id='ability_frag'},
    }}
    local fields = {'_downs_icon', '_deployable_icon', '_cables_icon', '_projectile_icon'}
    writes, images, reads = {}, {}, {}
    refs = {}
    for i, field in ipairs(fields) do
        local p = _inst[field]
        refs[i] = p
        local setter, assign, visible = p.set_visible, p.set_image, p.visible
        writes[i], images[i], reads[i] = 0, 0, 0
        p.set_visible = function(self, ...)
            writes[i] = writes[i] + 1
            return setter(self, ...)
        end
        p.set_image = function(self, ...)
            assert(visible(self) == false, 'a visible bitmap cannot be rebound')
            images[i] = images[i] + 1
            return assign(self, ...)
        end
        p.visible = function(self, ...)
            reads[i] = reads[i] + 1
            return visible(self, ...)
        end
    end
    function update(t)
        assert(_inst:update(actor, t) and _inst:verify(), 'real presentation and proof')
        for i, field in ipairs(fields) do assert(_inst[field] == refs[i]) end
    end
    function reset_counts()
        for i = 1, #fields do writes[i], images[i], reads[i] = 0, 0, 0 end
    end
    update(0)
    for i, p in ipairs(refs) do assert(p:visible() and images[i] == 1, 'positive bitmap binding') end
    reset_counts()
'''


def crew_card():
    lua, ok = _lua(setup=ICON_FIXTURE)
    assert ok
    _setup_card(lua, 'visibility_cost')
    lua.execute(SETUP)
    return lua


def counts(lua, name):
    return [lua.globals()[name][i] for i in range(1, 5)]


class CrewIconVisibilityCostTests(unittest.TestCase):
    def test_localize_equipment_only_when_text_fallback_is_displayed(self):
        lua = crew_card()
        lua.execute('''
            local raw, lookups = managers.localization.text, 0
            managers.localization.text = function(self, key, ...)
                if key == 'ammo_bag_name' or key == 'doctor_bag_name' then lookups = lookups + 1 end
                return raw(self, key, ...)
            end
            for i = 1, 6 do update(i * .05) end
            assert(_inst._equipment_text:text() == '2')
            assert(lookups == 0, 'unused deployable name lookups: ' .. lookups)
            local setter = refs[2].set_image
            refs[2].set_image = function() error('bitmap bind failed') end
            actor.equipment.deployable = {id='doctor_bag', name_id='doctor_bag_name', amount=0}
            update(.4)
            assert(lookups == 1 and not refs[2]:visible() and not refs[3]:visible())
            assert(_inst._exp.equipment_text.src == 'Doctor Bag x0')
            assert(_inst._exp.cables_text.src == 'x1' and _inst._exp.projectile_text.src == 'throwable charge2')
            refs[2].set_image = setter
            update(.45)
            assert(lookups == 1 and refs[2]:visible() and _inst._equipment_text:text() == '0')
        ''')

    def test_stable_icons_reuse_expected_keys_but_read_real_bitmap_keys(self):
        lua = crew_card()
        lua.execute('''
            local builds, observed = 0, 0
            local function id(path)
                return {key = function() return 'key:' .. path end}
            end
            Idstring = function(path) builds = builds + 1; return id(path) end
            for _, p in ipairs(refs) do
                local get = p.texture_name
                p.texture_name = function(self)
                    observed = observed + 1
                    return id(get(self))
                end
            end
            update(.01)
            builds, observed = 0, 0
            for i = 1, 6 do update(i * .05) end
            assert(observed == 48, 'each bitmap must be read during binding and proof')
            assert(builds == 0, 'redundant expected Idstring calls: ' .. builds)
            local get = refs[2].texture_name
            refs[2].texture_name = function() return id('wrong-atlas') end
            assert(not _inst:verify(), 'a cached expected key cannot prove a changed bitmap')
            refs[2].texture_name = get
            assert(_inst:verify())
        ''')

    def test_stable_render_only_reads_own_bitmaps(self):
        lua = crew_card()
        lua.execute('''
            for i = 1, 6 do update(i * .05) end
            for _, p in ipairs(refs) do assert(p:visible(), 'no change in visible icons') end
        ''')
        self.assertEqual(counts(lua, 'images'), [0, 0, 0, 0])
        self.assertEqual(counts(lua, 'writes'), [0, 0, 0, 0])
        self.assertEqual(counts(lua, 'reads'), [13, 13, 13, 13],
                         'one visibility read for rendering and one for proof, plus final assertion')

    def test_hidden_down_label_is_not_rewritten_when_heart_is_available(self):
        lua = crew_card()
        lua.execute('''
            update(.01) -- settle the fallback's initial zero-width fit
            local label = _inst._downs_label
            local raw_text, raw_visible, raw_size = label.set_text, label.set_visible, label.set_font_size
            label_writes = {0, 0, 0}
            label.set_text = function(self, ...) label_writes[1] = label_writes[1] + 1; return raw_text(self, ...) end
            label.set_visible = function(self, ...) label_writes[2] = label_writes[2] + 1; return raw_visible(self, ...) end
            label.set_font_size = function(self, ...) label_writes[3] = label_writes[3] + 1; return raw_size(self, ...) end
            for i = 1, 6 do update(i * .05) end
            assert(refs[1]:visible() and not label:visible() and label:text() == '')
        ''')
        g = lua.globals()
        self.assertEqual([g.label_writes[i] for i in range(1, 4)], [0, 0, 0])

    def test_only_changed_or_retired_icon_changes_visibility(self):
        lua = crew_card()
        lua.execute('''
            actor.equipment.deployable = {id='doctor_bag', amount=1, name_id='doctor_bag_name'}
            actor.equipment.projectile = nil
            update(.1)
            assert(refs[2]:visible() and refs[2]._texture_rect[1] == 32, 'changed atlas crop')
            assert(not refs[4]:visible(), 'retired projectile')
        ''')
        self.assertEqual(counts(lua, 'images'), [0, 1, 0, 0])
        self.assertEqual(counts(lua, 'writes'), [0, 2, 0, 1])

        lua.execute('''
            refs[1]:set_visible(false)
            reset_counts()
            update(.2)
            assert(refs[1]:visible() and not refs[4]:visible(), 'repair drift on the same bitmap')
        ''')
        self.assertEqual(counts(lua, 'images'), [0, 0, 0, 0])
        self.assertEqual(counts(lua, 'writes'), [1, 0, 0, 0])
