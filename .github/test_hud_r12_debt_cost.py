"""Live, bounded ancestry proofs for local delayed damage."""
import unittest

from test_hud_local_stoic import combat


class DebtProofTests(unittest.TestCase):
    def setUp(self):
        self.lua = combat(armored=True)
        self.lua.execute("debt(12); RT:update(mgr,1.1,.1); check_debt(12); check_block('100%')")

    def test_native_links_are_still_exact_after_reading_the_leaves(self):
        self.lua.execute('''
            local visible = dh.visible
            for _,p in ipairs({da, dh, delayed, radial, entry._player_panel}) do
                local parent = p:parent()
                assert(RT:_delayed_native_chain(mgr))
                function dh:visible()
                    -- Still under the same HUD, but no longer the same owner.
                    p._parent = panel_double
                    return visible(self)
                end
                local changed = RT:_delayed_native_chain(mgr)
                assert(p:parent()==panel_double and not changed, 'stale link: '..p._name)
                dh.visible, p._parent = visible, parent
                assert(RT:_delayed_native_chain(mgr)); check_debt(12)
            end
        ''')

    def test_share_only_the_common_suffix_of_each_live_proof(self):
        self.lua.execute('''
            local nodes = {entry._panel, entry._player_panel, radial, delayed, da, dh,
                RT._root_panel, P._root, G.root, G.health_fill, G._delayed_armor,
                unpack(G._delayed_health)}
            reads = {}
            for i,p in ipairs(nodes) do
                local parent = p.parent
                function p:parent() reads[i]=reads[i]+1; return parent(self) end
            end
            function sample()
                for i in ipairs(nodes) do reads[i]=0 end
                local chain = assert(RT:_delayed_native_chain(mgr))
                local state, why = RT:_delayed_source_state(mgr,chain)
                assert(state and state.debt==12 and why=='covered')
                return reads
            end
        ''')
        for _ in range(2):
            counts = list(self.lua.globals().sample().values())
            # Native descent and final readback; owned exposure and the separate
            # final root_exposed check still read live parents every invocation.
            self.assertEqual(counts[:6], [2] * 6)
            self.assertEqual(counts[6:], [3, 4, 2, 2, 1, 1, 1, 1, 1])

    def test_deepest_leaf_keeps_its_sixteen_edge_limit(self):
        self.lua.execute('''
            local chain = assert(RT:_delayed_native_chain(mgr))
            for _,p in ipairs({entry._panel, RT._root_panel}) do
                local parent, prev = p._parent, p._parent
                assert(prev == RT._parent_panel)
                for i=1,12 do
                    prev = prev:panel({name='level'..i})
                    prev:set_visible(true); prev:set_alpha(1)
                    p._parent = prev
                    local valid
                    if p==entry._panel then valid = RT:_delayed_native_chain(mgr)
                    else valid = RT:_delayed_source_state(mgr,chain) end
                    assert((not not valid)==(i<=11), p._name..' at '..i)
                end
                p._parent = parent
                assert(RT:_delayed_native_chain(mgr) and RT:_delayed_source_state(mgr,chain))
            end
        ''')

    def test_owned_exposure_and_each_leaf_are_fresh(self):
        self.lua.execute('''
            local chain = assert(RT:_delayed_native_chain(mgr))
            local function proof() return RT:_delayed_source_state(mgr,chain) end
            assert(proof())
            for _,p in ipairs({RT._root_panel, P._root, G.root, G.health_fill}) do
                local alpha = p.alpha
                for _,v in ipairs({0, 0/0, math.huge}) do
                    p.alpha=function() return v end
                    assert(not proof())
                    p.alpha=alpha; assert(proof())
                end
            end
            for _,p in ipairs({G.root,G.health_fill,G._delayed_armor,unpack(G._delayed_health)}) do
                local parent=p.parent
                p.parent=function() error('detached') end
                assert(not proof())
                p.parent=parent; assert(proof())
            end
            check_debt(12); check_block('100%')
        ''')

    def test_settled_proofs_reuse_code_not_native_readbacks(self):
        source, post = self.lua.execute('''
            local chain=assert(RT:_delayed_native_chain(mgr))
            local colors,alphas,parents=0,0,0
            for _,p in ipairs({hp,ar}) do
                local c=p.color
                function p:color() colors=colors+1; return c(self) end
            end
            for _,p in ipairs({da,dh}) do
                local a,owner=p.alpha,p.parent
                function p:alpha() alphas=alphas+1; return a(self) end
                function p:parent() parents=parents+1; return owner(self) end
            end
            local function inspect()
                local state,why=RT:_delayed_source_state(mgr,chain)
                assert(state and state.debt==12 and why=='covered')
            end
            local function after() RT:_delayed_replacement_post_priority(1.11) end
            local function growth(f)
                for i=1,32 do f() end
                colors,alphas,parents=0,0,0
                collectgarbage('stop')
                local start=collectgarbage('count')
                for i=1,128 do f() end
                local bytes=(collectgarbage('count')-start)*1024/128
                collectgarbage('restart')
                return bytes
            end
            local on=jit.status(); jit.off(); jit.flush()
            local source=growth(inspect); assert(colors==256)
            local post=growth(after); assert(alphas==256 and parents==256)
            if on then jit.on() end
            check_debt(12); check_block('100%')
            return source,post
        ''')
        # A detached source record is still expected; the held branch needs no closure.
        with self.subTest(path='source'):
            self.assertLess(source, 300)
        with self.subTest(path='post-priority'):
            self.assertLess(post, 32)

    def test_native_progress_is_read_from_userdata_and_recovers_on_the_same_leaf(self):
        self.lua.execute('''
            local chain=assert(RT:_delayed_native_chain(mgr))
            for _,p in ipairs({hp,ar}) do
                local original,proxy,reads=p.color,newproxy(true),0
                local mt=getmetatable(proxy)
                local function progress(value)
                    mt.__index=function(_,key)
                        assert(key=='r'); reads=reads+1; return value
                    end
                    function p:color() return proxy end
                end
                local function check(ok)
                    local state,why=RT:_delayed_source_state(mgr,chain)
                    if ok then assert(state and state.debt==12 and why=='covered')
                    else assert(not state and why=='native_color_unknown',why) end
                end
                progress(0); check(true); progress(1); check(true)
                for _,v in ipairs({-1e-10,1+1e-10,0/0,math.huge,false,'0'}) do
                    progress(v); check(false)
                end
                mt.__index=function() error('unreadable') end; check(false)
                function p:color() error('gone') end; check(false)
                function p:color() return nil end; check(false)
                progress(.35); check(true); assert(reads==9)
                p.color=original; check(true)
            end
            check_debt(12)
        ''')


class DebtPriorityTests(unittest.TestCase):
    def test_post_priority_releases_once_then_rechecks_restored_leaves(self):
        for change, conflict in [('dh:set_alpha(.000001)', True),
                                 ('da._parent=radial; da:set_alpha(.000001)', False),
                                 ("function dh:parent() error('lost') end", False),
                                 ('function da:alpha() return 0/0 end', False),
                                 ('RT._root_panel:set_alpha(0)', False)]:
            with self.subTest(change=change):
                vm = combat(armored=True)
                vm.execute('''
                    debt(12); RT:update(mgr,1.1,.1); check_debt(12)
                    local binding=RT._delayed_binding
                    local release,priority=RT._release_delayed_replacement,RT._apply_native_priority
                    local releases,passes=0,0
                    function RT:_release_delayed_replacement(...)
                        releases=releases+1; return release(self,...)
                    end
                    function RT:_apply_native_priority(t,...)
                        assert(releases==1 and t==1.12)
                        passes=passes+1; return priority(self,t,...)
                    end
                    RT:_delayed_replacement_post_priority(1.11); check_debt(12)
                    assert(releases==0 and passes==0)
                    ''' + change + '''
                    RT:_delayed_replacement_post_priority(1.12)
                    assert(releases==1 and passes==1)
                    if binding.conflict then assert(dh:alpha()==.000001 and da:alpha()==1) end
                    conflict=not not binding.conflict
                ''')
                self.assertEqual(vm.globals().conflict, conflict)
