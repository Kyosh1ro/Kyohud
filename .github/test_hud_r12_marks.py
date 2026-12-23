"""Inspect the atlas actually submitted to Diesel in independent, real-chunk scenes."""
from pathlib import Path
import unittest
from test_classic_render import runtime


MARK = 'guis/textures/kyohud/hud_marks'
FILE = Path(__file__).resolve().parents[1] / 'assets' / (MARK + '.dds')
ASSETS = r"""
    RT=kyohud.hud.runtime
    target='guis/textures/kyohud/hud_marks'
    local registered=false
    registrations,queries,ignored=0,0,0
    local oldid=Idstring
    Idstring=setmetatable({},{__call=function(_,name)
        if name==target or name=='texture' then return name end
        if oldid then return oldid(name) end
        return name
    end})
    local db=DB and DB.has
    DB=DB or {}
    function DB:has(kind,path)
        if path~=target then
            if db then return db(self,kind,path) end
            return type(path)=='string' and path:sub(1,18)=='guis/textures/pd2/'
        end
        queries=queries+1
        return registered and fault~='db'
    end
    blt={ignoretweak=function(path,kind)
        assert(path==target and kind=='texture'); ignored=ignored+1
    end}
    BLT={AssetManager={CreateEntry=function(self,path,kind,filename)
        assert(path==target and kind=='texture' and filename==expected_file,filename)
        registrations=registrations+1
        if fault=='entry' then error('refused') end
        registered=true
    end}}
    local open=io.open
    io.open=function(path,...)
        if path~=expected_file then return open(path,...) end
        opens=(opens or 0)+1
        if fault=='missing' then return nil end
        local f=assert(open(path,...))
        if fault~='truncated' and fault~='format' then return f end
        return {read=function(_,n)
            local s=f:read(n)
            if fault=='format' then return s:sub(1,16)..string.char(64,0,0,0)..s:sub(21) end
            return s
        end,seek=function(_,mode) return f:seek(mode)-(fault=='truncated' and 1 or 0) end,
            close=function() f:close();closed=true end}
    end
"""


def install(vm, fault=''):
    vm.globals().fault = fault
    vm.globals().expected_file = FILE.as_posix()
    vm.execute(ASSETS)


class Atlas(unittest.TestCase):
    def test_strict_file_and_registration_once_even_without_foundation(self):
        for fault in ('', 'missing', 'truncated', 'format', 'entry', 'db'):
            with self.subTest(fault=fault):
                vm = runtime()
                install(vm,fault)
                vm.execute("""
                    ModPath='another_mod/'
                    local s=RT:_player_dds('marks')
                    assert((s~=nil)==(fault==''),'marks not available')
                    assert(not RT._mounted and not kh.settings.enable_hud_foundation)
                    for i=1,20 do assert(RT:_player_dds('marks')==s) end
                    assert(opens==1)
                    if fault=='truncated' or fault=='format' or fault=='missing' then
                        assert(ignored==0 and registrations==0 and queries==1)
                        assert(fault=='missing' or closed)
                    else assert(ignored==1 and registrations==1 and queries==(fault=='entry' and 1 or 2)) end
                    fault='';RT._generation=RT._generation+1
                    local next=assert(RT:_player_dds('marks'))
                    assert(next~=s and next.texture==target)
                    local b={texture_name=function() return target end,
                        texture_width=function() return 512 end,texture_height=function() return 256 end}
                    assert(next:matches(b,{0,0,512,256}))
                    for _,bad in ipairs({{-1,0,4,8},{0,-1,4,8},{0,0,513,10},{1,1,1,256},
                        {0,0,0,8},{0,0,7,0},{0/0,0,1,1},{0,0,math.huge,1}}) do
                        assert(not next:matches(b,bad),'invalid crop accepted')
                    end
                """)

    def test_mark_alpha_profiles_follow_requested_slope_at_every_width(self):
        self.assertTrue(FILE.is_file(),'missing tintable mask atlas')
        from generate_hud_skin import make_marks
        data=FILE.read_bytes()
        self.assertEqual(len(data),128+512*256*4)
        self.assertEqual(make_marks(),data)
        self.assertTrue(all(c==255 for i,c in enumerate(data[128:]) if i%4!=3))
        vm=runtime()
        install(vm)
        crop=vm.eval('function(k,w,s) return RT:mark_crop(k,w,s) end')
        def alpha(x,y):
            return data[131+4*(int(y)*512+int(x))]/255
        for k in ('left','right','band'):
            for w,s in ((65,8.84),(246.2,10.4),(137,10.4),(580,10.4),(76,7),(124,6),(26,5)):
                x,y,tw,th=crop(k,w,s)
                self.assertGreaterEqual(min(x,y),2)
                self.assertLessEqual(x+tw,510)
                self.assertLessEqual(y+th,254)
                for t in (.15,.45,.75,.9):
                    pixels=[alpha(x+tw*(i+.5)/1500,y+th*t) for i in range(1500)]
                    self.assertTrue(any(0<a<1 for a in pixels))
                    start=0 if k=='right' else (1-t)*s
                    end=w if k=='left' else w-t*s
                    # Row centres have a quantized vertical phase on the source texture.
                    tolerance=1.5*w/tw+s/th
                    self.assertAlmostEqual(sum(pixels)*w/1500,end-start,delta=tolerance)
                    center=sum((i+.5)*a for i,a in enumerate(pixels))*w/1500/sum(pixels)
                    self.assertAlmostEqual(center,(start+end)/2,delta=tolerance)
        for w,s in ((10,7),(8,6),(12,7),(14,9),(17,8)):
            x,y,tw,th=crop('band',w,s)
            for t in (.1,.5,.9):
                pixels=[alpha(x+tw*(i+.5)/500,y+th*t) for i in range(500)]
                self.assertAlmostEqual(sum(pixels)*w/500,w-s,delta=.45)
        a,b=crop('arrow_l',7,0),crop('arrow_r',7,0)
        self.assertNotEqual(a,b)
        for i in range(int(a[2])):
            for j in range(int(a[3])):
                self.assertEqual(alpha(a[0]+i,a[1]+j),alpha(b[0]+b[2]-1-i,b[1]+j))
