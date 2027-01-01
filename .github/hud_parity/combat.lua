-- Death recipients for both isolated arms. Only the active one uses the combat UI.
tweak_data.weapon={held=gun:base():weapon_tweak_data()}
local pos={z=0}
function move:m_pos() return pos end
function move:m_head_pos() return 0 end
function move:cool() return false end
function move:team() return {} end
function player:id() return 1 end
function pm:current_state() return 'standard' end
function mvector3.copy(p) return setmetatable({z=p.z},{__sub=function(a,b) return a end}) end
function mvector3.set_z(p,z) p.z=z end
function mvector3.normalize() return 10 end
local group={is_enemy_special=ignore,all_criminals=function() return {[4]=true} end}
managers.groupai={state=function() return group end}
local sentry_base={sentry_gun=true}
function sentry_base:get_owner() return self.owner end
local sentry={base=function() return sentry_base end,key=function() return 5 end,
              movement=function() return move end,inventory=ignore}
local e={confirm=0,heads=0,lethal=0,stat=0,all=0,shots=0,notices=0,enemy=0,damage=0,
         sent=0,wire=0,mutator=0,listeners=0,unregister=0,disabled=0,health=-1}
local function count(k) return function() e[k]=e[k]+1 end end
managers.hud.on_hit_confirmed=count('confirm')
pm.on_headshot_dealt=count('heads');pm.on_lethal_headshot_dealt=count('lethal')
pm.on_damage_dealt=count('damage');Message.OnEnemyShot='shot'
function pm:send_message(k,_,u,a) assert(k=='shot' and u and a);e.shots=e.shots+1 end
function pm._message_system:notify(k,_,w,variant,target)
    assert(k=='kills' and w==gun and variant=='bullet' and target);e.notices=e.notices+1
end
managers.statistics.killed=count('stat');managers.statistics.killed_by_anyone=count('all')
managers.mutators.notify=count('mutator')
managers.enemy={on_enemy_died=count('enemy'),is_corpse_disposal_enabled=function() return false end}
CopDamage._notify_listeners=ignore
local last,packet,civilian
local function target(kind)
    local d=victim(kind)
    d._health=100;d._HEALTH_INIT=100;d._HEALTH_GRANULARITY=100;d._char_tweak={}
    d._head_body_name='head';d._ids_head_body_name='head';d._no_blood=true
    d.is_friendly_fire=ignore;d.chk_immune_to_attacker=ignore;d.check_medic_heal=ignore
    d.roll_critical_hit=ignore;d.get_damage_type=function() return 'hurt' end
    d._check_special_death_conditions=ignore;d._check_damage_achievements=ignore
    d._comment_death=ignore;d._show_death_hint=ignore;d._spawn_head_gadget=ignore
    d._update_debug_ws=ignore;d.chk_health_sequences=ignore;d.chk_disable_aoe_damage=ignore
    d._call_listeners=count('listeners');d._unregister_from_enemy_manager=count('unregister')
    -- Reuse the engine key deliberately: identity is the unit, not this integer.
    function d._unit:key() return 42 end
    function d._unit:get_body_index(name) return name=='head' and 1 or 2 end
    function d._unit:body(i)
        return {name=function() return i==1 and 'head' or 'torso' end,position=ignore,rotation=ignore}
    end
    local net={}
    function net:send(event,...)
        assert(event=='damage_bullet');packet={...};assert(#packet==6)
        e.sent=e.sent+1;if packet[6] then e.wire=e.wire+1 end
    end
    function d._unit:network() return net end
    return d
end
function shoot(kind,head,amount)
    if kind then last=target(kind) end
    local info={attacker_unit=player,weapon_unit=gun,variant='bullet',damage=amount or 100,
                col_ray={body=last._unit:body(head and 1 or 2),position={z=15},ray=0}}
    last:damage_bullet(info);e.health=last._health
end
function receive_bullet(owner,valid)
    if owner then
        sentry_base.owner=owner=='local' and player or {}
        last=target('cop')
        local source=target('cop');source._dead=true
        source:_send_bullet_attack_result({},owner=='player' and player or sentry,100,1,15,0)
    end
    packet[7]=valid and session or {};UnitNetworkHandler:damage_bullet(last._unit,unpack(packet))
    e.health=last._health
end
function civil(kind)
    if not civilian then
        civilian=target('civilian')
        function civilian._unit:interaction() return {set_active=function(_,enabled,notify)
            assert(enabled==false and notify==false);e.disabled=e.disabled+1 end} end
    end
    civilian:_on_damage_received({result={type=kind},attacker_unit=player,variant='bullet'})
end
function effects()
    e.deaths=originals();e.personal=pm._num_kills
    return e
end

if not kyohud then return end

-- Save the alignment requested from Diesel; text_rect is a font-relative double,
-- not a fixed number of pixels per UTF-8 byte or a claim about the shipped fonts.
local mt=getmetatable(native)
local text=mt.text
function mt:text(cfg)
    local p=text(self,cfg)
    p.align,p.vertical,p.visible=cfg.align,cfg.vertical,cfg.visible
    return p
end
function mt:text_rect()
    local glyphs=#self.label-select(2,self.label:gsub('[\128-\191]',''))
    return 0,0,glyphs*self.font_size*.51,self.font_size*1.12
end
function mt:set_shape(x,y,w,h)
    assert(alive(self));self.x,self.y,self.width,self.height=x,y,w,h
end
function mt:set_font_size(v) assert(alive(self));self.font_size=v end
function mt:set_w(w) assert(alive(self));self.width=w end
function mt:set_image(t,...)
    assert(alive(self) and self.kind=='bitmap');self.texture=t
    self.rect=select('#',...)>0 and {...} or nil
end
local has=DB.has
function DB:has(kind,path)
    if path=='guis/textures/pd2/cn_miniskull' then return true end
    return has(self,kind,path)
end
function managers.localization:text(k) return catalog[k] or k end
native.width,native.height=1920,1080
kh.settings.killfeed_size=5;kh.settings.killfeed_mode=mode;kh.settings.combat_style=style
kh.settings.show_total_score=true;kh.settings.show_best_streak=true
kh.settings.score_position_x=65;kh.settings.score_position_y=100
kh.settings.enable_buffs=false
step(.06)

local function world(p)
    local x,y=0,0
    while p~=native do
        x=x+p.x;y=y+p.y;p=p.parent
    end
    return x,y
end
local function rgb(p)
    local c=p.color
    return string.format('%02X%02X%02X',math.floor(c.r*255+.5),math.floor(c.g*255+.5),math.floor(c.b*255+.5))
end
local function live(p)
    if not p then return false end
    while p~=native do
        if not alive(p) or p.visible==false or not (p.alpha>0) then return false end
        p=p.parent
    end
    return alive(native) and native.visible~=false and (native.alpha or 1)>0
end
local function inspect_leaf(p, rects)
    local x,y=world(p)
    local w,h=p.width,p.height
    if w<=0 or h<=0 or x<0 or y<0 or x+w>native.width+.001 or y+h>native.height+.001 then return 'outside:'..(p.label or p.texture) end
    if p.kind=='text' then
        local _,_,tw,th=p:text_rect()
        if not (tw>0 and th>0 and tw<=w+.001 and th<=h+.001) then return 'clipped:'..p.label end
        -- Classic centers the front text in a box wider than its glyphs;
        -- the icon may occupy the unused padding to its left.
        if p.align=='center' then x=x+(w-tw)/2 elseif p.align=='right' then x=x+w-tw end
        if p.vertical=='center' then y=y+(h-th)/2 end
        w,h=tw,th
    end
    for _,r in ipairs(rects) do
        if x<r[3]-.001 and r[1]<x+w-.001 and y<r[4]-.001 and r[2]<y+h-.001 then
            return 'overlap:'..(p.label or p.texture)..'/'..r[5]
        end
    end
    rects[#rects+1]={x,y,x+w,y+h,p.label or p.texture}
end
function read_ink()
    local faults,rects,summary,marks,parts,banner,medals,score,mult={},{},{},{},{},{},{},{},{}
    local penalty,total='',''
    for _,p in ipairs(leaves()) do
        local owner=p.parent.name or ''
        local is_card=owner:match('^card_%d+$') or owner=='target'
        local group
        if p.kind=='bitmap' then
            if owner=='multiplier' then group=mult elseif is_card then group=parts else group=marks end
        elseif p.kind=='text' and p.label~='' then
            if is_card then group=parts
            elseif owner=='kyohud_heist_score' then group=score
            elseif owner=='kyohud_impact' or owner=='score' then group=summary
            elseif owner=='multiplier' then group=mult
            elseif p.layer==107 then group=banner
            elseif p.layer==105 then group=medals
            elseif p.layer~=106 and p.layer~=104 and live(p) then faults[#faults+1]='unknown:'..p.label end
        end
        -- The glow layers (104 and 106) are not additional announcements.
        if group and live(p) then
            if group==parts and p.label=='-25' then penalty=rgb(p) end
            if group==score and p.label and p.label:sub(1,1)=='-' then total=rgb(p) end
            local fault=inspect_leaf(p,rects)
            if fault then faults[#faults+1]=fault end
            group[#group+1]=p
        end
    end
    local function join(nodes)
        table.sort(nodes,function(a,b) return world(a)<world(b) end)
        local words={}
        for i,p in ipairs(nodes) do words[i]=p.label or p.texture end
        return table.concat(words,'|')
    end
    local d=kh._dynamic_feed
    local progress=d and live(d.track) and live(d.fill) and d.fill.width/d.track.width or nil
    return join(parts),join(score),join(summary),join(mult),join(banner),join(medals),join(marks),
        table.concat(faults,','),progress,penalty,total,kh._kill_combo.count,
        kh._weapon_streaks.shotgun and kh._weapon_streaks.shotgun.count or 0,
        kh._heist_kill_count,kh._sentry_kill_count,violations
end
