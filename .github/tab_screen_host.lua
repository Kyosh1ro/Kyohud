-- Desktop heist inputs and the Diesel boundary. The checkout supplies the Tab
-- factory, contents, layout, animations, controller action and loot publication.
local original=...
local s,g,hud=scene,notice_gui,scene.hud
local P=getmetatable(panel_double).__index
tab={original=original,writes={},foreign={},hud_labels={}}
local t=tab
local function noop() end
local function no() return false end
local function constant(v) return function() return v end end
IS_PC=true
Application.multiplier=constant(1)
math.lerp=function(a,b,x) return a+(b-a)*x end
print=noop
MenuCallbackHandler={}; SavePath='fixture-memory:/'
io.open=function(_,mode) assert(mode=='r'); return nil end
os.rename=function(a,b) assert(a:sub(1,#SavePath)==SavePath and b:sub(1,#SavePath)==SavePath); return nil end
-- Extended UI's unused scrolling classes need no Diesel implementation.
for _,name in ipairs({'ExtendedPanel','UiPlacer','ScrollablePanel'}) do package.loaded['lib/managers/menu/'..name]=true end
ScrollablePanel=class()
local menu=tweak_data.menu
menu.pd2_medium_font,menu.pd2_small_font,menu.pd2_large_font='fonts/font_medium_mf','fonts/font_small_mf','fonts/font_large_mf'
menu.pd2_medium_font_size,menu.pd2_small_font_size,menu.pd2_tiny_font_size=24,20,16
menu.pd2_tiny_font=menu.pd2_small_font
tweak_data.hud_stats={objectives_font=menu.pd2_medium_font,objective_desc_font=menu.pd2_medium_font,objectives_title_size=28,loot_size=24}
tweak_data.hud.medium_font,tweak_data.hud.active_objective_title_font_size=menu.pd2_medium_font,24
tweak_data.screen_colors={text=Color.white,risk=Color.white,achievement_grey=Color.white}
-- Color division is used by the native tracked achievement progress bar.
local make_color=getmetatable(Color).__call
getmetatable(Color).__call=function(...)
    local color=make_color(...)
    getmetatable(color).__div=function(v,n) return Color(v.a/n,v.r/n,v.g/n,v.b/n) end
    return color
end
Global=Global or {}; Global.game_settings={single_player=false}
managers.skirmish={is_skirmish=no}; managers.crime_spree={is_active=no}; managers.mutators={are_mutators_active=no}
managers.job={current_job_id=constant('bank'),current_job_data=constant({}),current_stage_data=constant({}),
    current_level_data=constant({name_id='level_bank'}),current_level_id=constant('bank'),current_job_chain_data=constant({{}, {}}),
    current_stage=constant(1),is_level_ghostable=no,has_active_job=constant(true),current_job_stars=constant(1),current_difficulty_stars=constant(1)}
tweak_data.levels={bank={}}; tweak_data.difficulties={[3]='hard'}; tweak_data.difficulty_name_ids={hard='level_hard'}
tweak_data.narrative={job_chain=managers.job.current_job_chain_data}
local translations={level_bank='Branch Bank',level_hard='Hard',menu_lobby_difficulty_title='Difficulty',hud_objective='Objectives',
    hud_stats_bags_secured='Bags secured',hud_stats_bags_secured_value='Bag value',hud_body_bags='Body bags',hud_instant_cash='Instant cash',
    hud_stats_tracked='Tracked',track_name='Inside job',track_desc='Visit the vault.',menu_es_playing_track='Playing:'}
local fallback=managers.localization.text
function managers.localization:text(k,args)
    if k=='hud_days_title' then return ('Day %d/%d'):format(args.DAY,args.DAYS) end
    if k=='hud_day_payout' then return 'Payout '..args.MONEY end
    return translations[k] or fallback(self,k,args)
end
function managers.localization:to_upper_text(k,...) return string.upper(self:text(k,...)) end
managers.objectives={get_active_objectives=constant({vault={text='Open the vault',description='Find the keycard.'}})}
managers.music={current_track_string=constant('The Mark')}; managers.groupai={state=constant({whisper_mode=no})}
PlayerManager.has_category_upgrade=no; PlayerManager.get_body_bags_amount=constant(3)
t.progress=2
tweak_data.achievement={visual={entry={icon_id='tracked_icon',name_id='track_name',desc_id='track_desc',
    progress={update='second',max=10,get=function() return t.progress end}}}}
local tracked={'entry'}
managers.achievment={get_tracked_fill=constant(tracked),get_info=constant({awarded=false})}
function t.fill_tracker()
    -- Source input only: AchievmentManager.MAX_TRACKED is four. HUDStatsScreen
    -- still constructs, lays out and updates every row itself.
    for _,title in ipairs({'The extra mile','Last one out','Spotter'}) do
        local id='entry'..(#tracked+1)
        translations[id]=title; tracked[#tracked+1]=id
        tweak_data.achievement.visual[id]={icon_id='tracked_icon',name_id=id,desc_id='track_desc',
            progress=tweak_data.achievement.visual.entry.progress}
    end
end
local icons={bag_icon={'guis/textures/pd2/hud_tabs',{2,34,20,17}},equipment_body_bag={'test/body_bag',{0,0,17,17}},
    tracked_icon={'test/tracked',{0,0,50,50}}}
tweak_data.hud_icons=tweak_data.hud_icons or {}
function tweak_data.hud_icons:get_icon_data(id) if icons[id] then return unpack(icons[id]) end end
tweak_data.hud_icons.get_icon_or=tweak_data.hud_icons.get_icon_data
LootManager,MoneyManager,ExperienceManager=class(),{},{}
tweak_data.carry={gold={},painting={},small_loot={cash=175}}
tweak_data.get_value=constant(100000)
LootManager.check_achievements=noop -- no awards or unconnected mission triggers in this scene
managers.money=setmetatable({get_bag_value=function(_,id) return assert(({gold=1250,painting=800,cash=175})[id]) end,
    get_tweak_value=constant(1),get_contract_difficulty_multiplier=constant(0),get_potential_payout_from_current_stage=constant(7500)},
    {__index=MoneyManager})
managers.experience=setmetatable({_cash_sign='$',_cash_tousand_separator=','},{__index=ExperienceManager})
HUDManager.STATS_SCREEN_FULLSCREEN=Idstring('guis/stats_screen/stats_screen_fullscreen')
HUDManager.STATS_SCREEN_SAFERECT=Idstring('guis/stats_screen/stats_screen_saferect_pd2')
hud._updators={}; HUDManager._update_name_labels=noop; HUDManager._update_waypoints=noop

function t.under(p,root)
    while p do if p==root then return true end; p=p:parent() end
    return false
end
P.position=function(p) return p:x(),p:y() end; P.lefttop=P.position
P.rightbottom=function(p) return p:right(),p:bottom() end
P.set_lefttop=P.set_position
function P:set_leftbottom(x,y) self:set_position(x,y-self:h()) end
function P:grow(w,h) self:set_size(self:w()+w,self:h()+h) end
function P:word_wrap() return self._words end
function P:world_layer()
    local layer,p=0,self
    while p do layer=layer+p:layer(); p=p:parent() end
    return layer
end
-- Supply default sizes, localization and array-order children on the stats GUI.
-- In particular, keep_w loot labels fill their cell; their *ink* does not.
local serial=0
for _,k in ipairs({'panel','text','bitmap','rect','polygon'}) do
    local make=P[k]
    P[k]=function(p,cfg,...)
        local q=make(p,cfg,...)
        if k=='text' and type(cfg)~='table' then return q end
        cfg=cfg or {}
        if cfg.alpha~=nil then q._alpha=cfg.alpha end
        if t.under(p,t.full) then
            serial=serial+1; q._tab_order=serial
            local atlas=cfg.texture_rect
            q._w=cfg.w or (atlas and atlas[3]) or (cfg.texture=='guis/textures/pd2/hud_corner' and 8) or p:w()
            q._h=cfg.h or (atlas and atlas[4]) or (cfg.texture=='guis/textures/pd2/hud_corner' and 8) or p:h()
            q._words,q._wrap,q._font=cfg.word_wrap,cfg.wrap,cfg.font
            if cfg.text_id then q._text=managers.localization:text(cfg.text_id) end
        end
        return q
    end
end
local children=P.children
function P:children()
    local map=children(self)
    if not t.under(self,t.full) then return map end
    local list={}; for _,q in pairs(map) do list[#list+1]=q end
    table.sort(list,function(a,b) return a._tab_order<b._tab_order end); return list
end
local function attach(ws,p)
    local root=ws:panel(); root._children[p:name()]=p; p._parent=root; p:set_shape(0,0,root:w(),root:h())
end
-- The .gui files are not in the Lua checkout. These are the desktop XML contracts,
-- checked against the installed assets (SHA-256 prefixes: full 8f57f63bca72,
-- safe aa71669675ee, ordinary player bdd754ef9868, player fullscreen ee1652073d6a).
-- The player GUIs have default/zero layer. The stats GUIs grow to their workspace;
-- the *safe* setup script calls the factory after load_hud registers both components.
function P:gui(id)
    assert(id==HUDManager.STATS_SCREEN_FULLSCREEN or id==HUDManager.STATS_SCREEN_SAFERECT)
    local full=id==HUDManager.STATS_SCREEN_FULLSCREEN
    local p=self:panel({name=id:key(),w=self:w(),h=self:h(),layer=full and 55 or 51}); p._script={panel=p}
    if full then
        t.full=p
        p._script.get_bounding_box_list=function() return {} end
        if original then t.xml_shade=p:rect({color=Color(.8,0,0,0),w=p:w(),h=p:h()}) end
    else
        t.safe=p
        p._script.setup=function() managers.hud:_setup_stats_screen() end
    end
    return p
end
local function portable_component(ws,id)
    local p=ws:panel():gui(id); p:hide(); hud._component_map[id:key()]={panel=p,overlay_list={},mutex_list={}}
end
function t.setup(w,h)
    t.width,t.height=w,h
    local safe={x=.032,y=.032,width=.936,height=.936}; local px={x=math.round(w*safe.x),y=math.round(h*safe.y),
        width=math.round(w*safe.width),height=math.round(h*safe.height)}
    if original then
        managers.gui_data=GuiDataManager:new(Overlay:gui(),{x=w,y=h},px,safe,w/h); hud:_setup_workspaces()
    else
        -- Two distinct workspaces even without the optional native layout code.
        hud._workspace=Overlay:gui():create_scaled_screen_workspace(); hud._workspace:set_screen(1280,1280*h/w,0,0,w)
        hud._saferect=Overlay:gui():create_scaled_screen_workspace(); hud._saferect:set_screen(1200,1200*h/w,px.x,px.y,px.width)
    end
    attach(hud._saferect,s.player.panel); attach(hud._workspace,s.full.panel)
    for key,v in pairs(hud._component_map) do v.bb_list={}; v.idstring=Idstring(key) end
    for _,name in ipairs({'teammates_panel','objectives_panel','chat_panel'}) do
        local p=s.player.panel:panel({name=name,w=200,h=120})
        t.hud_labels[name]=p:text({text=name..' sentinel',w=180,h=16})
    end
    local base=setmetatable({_stats_screen_visible=false},{__index=PlayerBase})
    local unit=s.pm:player_unit(); unit.base=constant(base); t.base=base
    local controller={enabled=constant(true),get_any_input_pressed=function() return t.edge=='press' end,
        get_any_input_released=function() return t.edge=='release' end,get_any_input=function() return t.edge~='release' end,
        get_input_pressed=function(_,k) return k=='stats_screen' and t.edge=='press' end,
        get_input_released=function(_,k) return k=='stats_screen' and t.edge=='release' end,
        get_input_bool=function(_,k) return k=='stats_screen' and t.edge~='release' end}
    t.standard=setmetatable({_unit=unit,_ext_movement={current_state_name=constant('standard')},
        _state_data={controller_enabled=true},_controller=controller},{__index=function(_,k)
        if PlayerStandard[k] then return PlayerStandard[k] end
        -- No movement, weapon action or pickup during the native input check.
        if k:match('^_check_') or k:match('^_update_') or k=='_determine_move_direction' or k=='_find_pickups' then return noop end
    end})
    managers.loot=setmetatable({_global={secured={{carry_id='gold',multiplier=1},{carry_id='cash',multiplier=1}},
        mandatory_bags={amount=2,carry_id='gold'}},_triggers={}},{__index=LootManager})
end
function t.mount_portable()
    -- Populated portable surfaces; no replica of the stock animation or bag accounting.
    portable_component(hud._workspace,hud.STATS_SCREEN_FULLSCREEN); portable_component(hud._saferect,hud.STATS_SCREEN_SAFERECT)
    t.left=t.full:panel({x=10,y=10,w=400,h=t.full:h()-20}); t.right=t.full:panel({x=t.full:w()-410,y=10,w=400,h=t.left:h()})
    t.bottom=t.full:panel({}); t.left:text({text='OPEN THE VAULT',x=10,y=48,w=220,h=24,font_size=24})
    t.counter=t.left:text({text='1/2',x=310,y=t.left:h()-95,w=60,h=24,font_size=24})
    t.right:text({text='Inside job',x=20,y=54,w=170,h=24,font_size=24})
end
function t.input(edge)
    t.edge=edge
    if original then
        PlayerStandard._update_check_actions(t.standard,s.time,.016,false)
        local view=assert(hud._hud_statsscreen)
        assert(getmetatable(view)==HUDStatsScreen and view._panel==t.full and not t.full:child(t.xml_shade:name()))
        t.left,t.right,t.bottom=view._left._panel,view._right._panel,view._bottom
    elseif edge=='press' then t.full:show() elseif edge=='release' then t.full:hide() end
end
function t.bank(id)
    if original then managers.loot:sync_secure_loot(id,1,true,1)
    else t.counter:set_text(id=='gold' and '2/2' or '2/2+1') end
end
function t.frame(dt) s.time=s.time+dt; g.advance(dt); hud:update(s.time,dt) end
