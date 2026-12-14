"""Observe real rendered TAB cells, including stable-row work budgets."""
import unittest
from hud_r27_fixture import tab_runtime


class TeamTabKillRenderTests(unittest.TestCase):
    def test_plain_numbers_are_not_rewritten_when_the_same_totals_are_confirmed(self):
        vm = tab_runtime()
        vm.execute(r'''
            peer.mods={{name='KyoHUD - Killfeed & Combat Score'}}
            for i=1,91 do death(make_unit(i<=27 and 'shield' or 'swat'),remote_unit) end
            tab_edge('press')
            assert(tab_count(2,'kills')=='91' and tab_count(2,'specials')=='27')
            local row=s.full.panel:child('kyohud_team_tab'):child('team'):child('row_2')
            local writes,fits=0,0
            for _,key in ipairs({'kills','specials'}) do
                local p=row:child(key)
                local set,measure=p.set_text,p.text_rect
                function p:set_text(text) writes=writes+1;return set(self,text) end
                function p:text_rect() fits=fits+1;return measure(self) end
            end
            local q=sent[#sent];local nonce=q[3]:match('Q:(%d+)')
            wire[q[2]]('R:'..nonce..':91:27:0',2);tab.frame(.26)
            assert(tab_count(2,'kills')=='91' and tab_count(2,'specials')=='27')
            assert(writes==0 and fits==0)
            death(make_unit('swat'),remote_unit);tab.frame(.26)
            assert(writes==1 and fits==1)
            assert(tab_count(2,'kills')=='92' and tab_count(2,'specials')=='27')
        ''')

    def test_closed_open_hold_one_counter_and_reopen_use_live_observations(self):
        vm = tab_runtime()
        vm.execute(r'''
            death(make_unit('shield'),remote_unit)
            tab_edge('press')
            assert(observe().visible and tab_count(2,'kills')=='1' and tab_count(2,'specials')=='1')
            tab.frame(.26)
            local root=s.full.panel:child('kyohud_team_tab')
            local team=root:child('team')
            local rows={}
            writes, fits = 0,0
            for i=1,4 do
                local row=team:child('row_'..i);rows[i]=row
                for _,p in pairs(row:children()) do
                    for _,key in ipairs({'set_text','set_font_size','set_x','set_w','set_shape'}) do
                        local f=p[key]
                        if f then p[key]=function(self,...) writes=writes+1;return f(self,...) end end
                    end
                    local f=p.text_rect
                    if p._kind=='text' then p.text_rect=function(self,...) fits=fits+1;return f(self,...) end end
                end
            end
            tab.frame(.26);tab.frame(.26)
            assert(writes==0 and fits==0,'unchanged crew rows were rewritten or refitted')
            death(make_unit('swat'),remote_unit);tab.frame(.26)
            assert(tab_count(2,'kills')=='2' and tab_count(2,'specials')=='1')
            assert(writes==1 and fits==1,'only the changed text needs a write and a live fit')
            assert(root==s.full.panel:child('kyohud_team_tab'),'a kill reconstructed the TAB')
            tab_edge('release');death(make_unit('medic'),remote_unit)
            tab_edge('press')
            assert(observe().visible and tab_count(2,'kills')=='3' and tab_count(2,'specials')=='2')
        ''')

    def test_changed_counter_repairs_font_drift_and_still_shrinks_when_required(self):
        vm = tab_runtime()
        vm.execute(r'''
            death(make_unit('swat'),remote_unit);tab_edge('press')
            local root=s.full.panel:child('kyohud_team_tab')
            local p=root:child('team'):child('row_2'):child('kills')
            local size=p:font_size();p:set_font_size(13)
            local set=p.set_font_size;local writes=0
            function p:set_font_size(n) writes=writes+1;return set(self,n) end
            death(make_unit('swat'),remote_unit);tab.frame(.26)
            assert(p:font_size()==size and p:text()=='2' and writes==1)
            death(make_unit('swat'),remote_unit);tab.frame(.26)
            assert(writes==1 and p:text()=='3','nominal font was rewritten')
            for i=4,1000 do death(make_unit('swat'),remote_unit) end
            tab.frame(.26)
            assert(p:text()=='1000' and p:font_size()==size)
            for i=1001,10000 do death(make_unit('swat'),remote_unit) end
            tab.frame(.26)
            local _,_,w,h=p:text_rect()
            assert(p:font_size()<size and w<=p:w()+.5 and h<=p:h()+.5 and p:text()=='10000')
            assert(observe().visible and root==s.full.panel:child('kyohud_team_tab'))
        ''')

    def test_closed_tab_does_not_poll_count_or_redraw_between_deaths(self):
        vm = tab_runtime()
        vm.execute(r'''
            tab.frame(.6);tab.frame(.06);tab_edge('press');tab_edge('release')
            local k=kyohud.team_tab_kills
            local on,counts,rows=k.on_death,k.counts,data.rows
            local events,reads,refreshes,full=0,0,0,0
            function k:on_death(...) events=events+1;return on(self,...) end
            function k:counts(...) reads=reads+1;return counts(self,...) end
            function data:rows(...) refreshes=refreshes+1;return rows(self,...) end
            for i=1,240 do
                tab.frame(1/120)
                if kyohud.hud.crew._update_ran_now then full=full+1 end
            end
            assert(full>0 and full<240 and events==0 and reads==0 and refreshes==0)
            for i=1,8 do death(make_unit('swat'),remote_unit) end
            assert(events==8 and reads==0 and refreshes==0 and #sent==0 and not observe().found)
            tab_edge('press')
            assert(reads==3 and refreshes==1 and tab_count(2,'kills')=='8' and #sent==0)
        ''')

    def test_probe_counts_real_deaths_and_stops_clock_reads_after_capture(self):
        from test_hud_residual_probe import INSTALL_CLOCK_AND_LOG_COUNTERS, _rearm_with_sentinel
        vm = tab_runtime()
        vm.execute(INSTALL_CLOCK_AND_LOG_COUNTERS)
        vm.execute('R=kyohud.hud.runtime')
        _rearm_with_sentinel(vm)
        vm.execute(r'''
            tab.frame(2);tab.frame(5.1)
            assert(R._residual_probe.active and not R._residual_probe.done)
            death(make_unit('shield'),remote_unit)
            tab.frame(20.1)
            assert(R._residual_probe.done)
            local before=clock_reads
            death(make_unit('swat'),remote_unit)
            assert(clock_reads==before,'completed capture still reads its clock')
        ''')
        self.assertIn('; team_tab_kill_event 1 ', vm.eval("table.concat(log_texts,'\\n')"))

    def test_unknown_zero_and_plain_numbers_across_expiry(self):
        vm = tab_runtime()
        vm.execute(r'''
            peer.mods={{name='KyoHUD - Killfeed & Combat Score'}}
            tab_edge('press');assert(tab_count(2,'kills')=='—')
            local q=sent[#sent];nonce=q[3]:match('Q:(%d+)');channel=q[2]
            wire[channel]('R:'..nonce..':0:0:0',2);tab.frame(.26)
            assert(tab_count(2,'kills')=='0' and tab_count(2,'specials')=='0')
            death(make_unit('shield'),remote_unit);tab.frame(.26)
            assert(tab_count(2,'kills')=='1' and tab_count(2,'specials')=='1')
            tab.frame(13)
            assert(tab_count(2,'kills')=='1' and tab_count(2,'specials')=='1')
            q=sent[#sent];nonce=q[3]:match('Q:(%d+)')
            wire[channel]('R:'..nonce..':5:2:0',2);tab.frame(.26)
            assert(tab_count(2,'kills')=='5' and tab_count(2,'specials')=='2')
        ''')


if __name__ == '__main__':
    unittest.main()
