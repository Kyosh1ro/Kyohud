"""Exercise repeat draws, live read failures, and the same-update watch report."""
import unittest

from test_hud_assault_r28 import scene
from test_hud_hitch_watch import watching
from test_hud_local_h5_lifecycle import _local_runtime


class WeaponAssaultCost(unittest.TestCase):
    def test_throwing_native_handle_rejects_wave_then_recovers(self):
        scene('skirmish', False, 9).execute('''
            RT:mount(H);start(2);tick();covered(2)
            local raw=alive
            alive=function(p)
                if p==WI then error('unreadable wave icon') end
                return raw(p)
            end
            tick();alive=raw;released()
            assert(not A._root_panel:visible())
            tick(.51);covered(2)
        ''')

    def test_wave_visibility_writes_only_on_change(self):
        for host in (True, False):
            with self.subTest(host=host):
                scene('skirmish', host, 9).execute('''
                    RT:mount(H); start(2); tick(); covered(2)
                    local p=A._root_panel
                    local set,n=p.set_visible,0
                    p.set_visible=function(self,v) n=n+1;return set(self,v) end
                    tick();covered(2);assert(n==0,'stable writes: '..n)
                    set(p,false);tick();covered(2);assert(n==1)
                    local q=A._ticker_a
                    local layer=q.layer
                    q.layer=function() error('unreadable') end
                    tick();released();assert(not p:visible())
                    q.layer=layer;tick(.51);covered(2)
                ''')

    def test_wave_rechecks_each_handle_inside_target_resolution(self):
        scene('safehouse', True, 3).execute('''
            RT:mount(H);start(2);tick();covered(2)
            local raw,live,reads,nested=pcall,alive,0,0
            alive=function(p)
                if p==WI then reads=reads+1 end
                return live(p)
            end
            pcall=function(fn,obj,...)
                if obj==WI and fn==alive then nested=nested+1 end
                return raw(fn,obj,...)
            end
            for i=1,2 do assert(A:_resolve_native_targets(A._native_targets)==A._native_targets) end
            pcall=raw;alive=live
            assert(reads==2 and nested==0,'native handle must be read once per resolution')
            local p=A._ticker_a
            local parent=p.parent
            p.parent=function() error('detached') end
            assert(not A:_verify_render_light())
            p.parent=parent;assert(A:_verify_render_light())
        ''')

    def test_weapon_render_reuses_code_not_proofs(self):
        _local_runtime().execute('''
            local w=kyohud.hud.weapons
            local raw,seen,second,n=pcall,{},false,0
            pcall=function(fn,...)
                if second and not seen[fn] then n=n+1 end
                seen[fn]=true;return raw(fn,...)
            end
            for i=1,2 do
                w:_apply(); w:_render();assert(w:verify());second=true
            end
            pcall=raw;assert(next(seen) and n==0,'fresh protected functions: '..n)
            local p=w._cards[1]._ammo_text
            local s=p:text();p:set_text('wrong');assert(not w:verify())
            w:_render();assert(w:verify() and p:text()==s)
            local x=w._root.x;w._root.x=function() error('missing') end
            assert(not w:verify());w._root.x=x;assert(w:verify())
        ''')

    def test_watch_attributes_weapon_and_assault_work(self):
        watching().execute('''
            local now=1;os.clock=function() return now end
            local w=kyohud.hud.weapons
            local render=w._render
            w._render=function(...) now=now+.004;return render(...) end
            w._wua=1;tick(155);tick(165)
            local s=log_texts[2]
            assert(s and #s<=1600 and s:find('peak_weapons=4.000',1,true),'weapon time')
            assert(s:find('peak_weapon_render=4.000',1,true) and s:find('peak_counter_layout='))
            assert(s:find('peak_assault_native=') and s:find('peak_assault_verify_light='))
        ''')
