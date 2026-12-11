local function build_team_tab_layout(root, ntracked, report, preferred_width)
	local rh = root:h()
	if rh < 680 then
		if report then report("layout.height", "size=%g min=680", rh) end
		return nil
	end

	local available = root:w() - 72
	if available < 920 then
		if report then report("layout.width", "size=%g min=920", available) end
		return nil
	end

	-- Keep the workspace qualification, but don't stretch a narrow font or a
	-- short translation to the edge of that workspace. Size once per press.
	local board_w = math.min(available, 960, math.max(800, math.ceil(preferred_width or 960)))
	local board_x = math.floor((root:w() - board_w) / 2)
	local header_h, team_h, gap = 50, 164, 4
	local strip_y = (ntracked and ntracked > 0) and 98 or 43
	local strip_h = 22
	local footer_offset = header_h + gap + team_h + gap
	local footer_height = strip_y + strip_h + 3
	local board_y = math.floor((rh - (footer_offset + footer_height)) / 2)

	local dark = Color(.88, .04, .065, .08)
	local row_a = Color(.86, .10, .145, .16)
	local row_b = Color(.80, .075, .105, .12)
	local accent = kyohud.HUD_ACCENT_COLOR
	local function backdrop(p, color)
		p:rect({x = 0, y = 0, w = p:w(), h = p:h(), color = color, layer = 0})
	end

	local header = root:panel({
		name = "header",
		x = board_x,
		y = board_y,
		w = board_w,
		h = header_h,
	})
	backdrop(header, dark)
	header:rect({
		name = "accent",
		color = accent,
		x = 0,
		y = 0,
		w = board_w,
		h = 2,
		layer = 1,
	})

	local loot_x = math.floor(board_w * .46)
	local loot = header:panel({
		name = "loot",
		x = loot_x,
		y = 2,
		w = math.floor(board_w * .74) - loot_x,
		h = header_h - 4,
	})

	local team = root:panel({
		name = "team",
		x = board_x,
		y = header:bottom() + gap,
		w = board_w,
		h = team_h,
	})
	backdrop(team, dark)

	local rows = {}
	for i = 1, 4 do
		local row = team:panel({
			name = "row_" .. tostring(i),
			x = 8,
			y = 22 + (i - 1) * 35,
			w = team:w() - 16,
			h = 34,
		})
		backdrop(row, i % 2 == 1 and row_a or row_b)
		rows[i] = row
	end

	local footer = root:panel({
		name = "footer",
		x = board_x,
		y = board_y + footer_offset,
		w = board_w,
		h = footer_height,
	})
	backdrop(footer, dark)

	local tracks = {}
	if ntracked and ntracked > 0 then
		local margin = 12
		local gap = 6
		local inner_w = footer:w() - 24
		local track_w = math.floor((inner_w - gap * (ntracked - 1)) / ntracked)
		for i = 1, ntracked do
			local track = footer:panel({
				name = "track_" .. tostring(i),
				x = margin + (i - 1) * (track_w + gap),
				y = 20,
				w = track_w,
				h = 75,
			})
			backdrop(track, row_b)
			tracks[i] = track
		end
	end

	local summary = footer:panel({
		name = "summary",
		x = 12,
		y = strip_y,
		w = board_w - 24,
		h = strip_h,
	})

	return {
		header = header,
		loot = loot,
		team = team,
		rows = rows,
		footer = footer,
		tracks = tracks,
		summary = summary,
	}
end

kyohud.team_tab_layout = build_team_tab_layout
return build_team_tab_layout
