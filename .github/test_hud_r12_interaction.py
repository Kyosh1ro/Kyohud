"""A completed hold is not a successful repair or a successful pager."""
import unittest
from test_hud_exclusive_interaction_bar import boot


class EndOfHold(unittest.TestCase):
    def test_completion_has_no_success_claim_and_cancellation_has_no_trace(self):
        for complete in ('nil','false','true'):
            with self.subTest(complete=complete):
                lua=boot()
                lua.execute('done='+complete+"""
                    manager:show_interaction_bar(0,8); manager:set_interaction_bar_width(8,8)
                    assert(showing()); local track=bar():child('track')
                    local x,y=bar():x()+track:x(),bar():y()+track:y()
                    state._interact_expire_t=nil; state._interact_params=nil
                    manager:hide_interaction_bar(done)
                    assert(not showing() and starts==0 and flashes==0 and not native._interact_circle)
                    local line=foundation:child('kyohud_hold_end')
                    if done~=true then assert(not line or not line:visible()); return end
                    assert(line and line:visible() and line:alpha()==1,'no completion cue')
                    assert(line:parent()==foundation and foundation:visible() and foundation:alpha()>0)
                    assert(line:x()==x and line:y()==y and line:w()==track:w() and line:h()==track:h())
                    assert(line:color().b>line:color().g and line:color().g>line:color().r and not next(line:children()))
                    rt:update(manager,1,.01); rt:update(manager,1.29,.29)
                    assert(line:visible() and math.abs(line:alpha()-.5)<.001 and line:w()==track:w())
                    rt:update(manager,1.3,0); assert(math.abs(line:alpha()-.5)<.001)
                    rt:update(manager,1.6,.31); assert(not line:visible())
                    assert(flashes==0 and starts==0 and prompt:visible() and prompt:text()==utf8.to_upper(label))
                """)

    def test_successor_disable_and_native_handoff(self):
        boot().execute("""
            function finish()
                manager:show_interaction_bar(0,8); assert(showing()); manager:hide_interaction_bar(true)
                local f=assert(foundation:child('kyohud_hold_end')); assert(f:visible()); return f
            end
            local f=finish(); manager:show_interaction_bar(0,8); assert(showing() and not f:visible())
            manager:hide_interaction_bar(false); assert(not f:visible())
            assert(finish()==f); kyohud.settings.enable_interaction_bar=false; rt:refresh_settings(manager)
            assert(not f:visible()); manager:show_interaction_bar(0,8); manager:hide_interaction_bar(true)
            assert(not f:visible() and starts==1 and flashes==1)
            kyohud.settings.enable_interaction_bar=true
            foundation:remove(f); local other=foundation:rect({name='kyohud_hold_end',w=1,h=2}); other:set_alpha(.12)
            manager:show_interaction_bar(0,8); manager:hide_interaction_bar(true); rt:update(manager,1,.1)
            assert(other:alpha()==.12 and other:visible() and starts==1 and flashes==1)
        """)
