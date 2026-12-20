# The clean view's look (joon 2026-12-07: "polish up the ui ... it is too rough"): one small kit that every piece
# of its screen is drawn with, so the HUD reads as one thing. Two surfaces only: a dark "plate" under everything
# the client says (status, chat, keys, names, place tags, the E list, an ask) and cream "paper" under everything
# a person says (speech bubbles). Drawing only; what is shown and to whom is game_rules.gd and the server's.
#
# What it follows, each a published source (the PR cites them):
# - Text is never bare on the map: it sits on a solid backing and clears 4.5:1 against it, 7:1 for body text
#   (Xbox Accessibility Guidelines 101 text display and 102 contrast; Game Accessibility Guidelines, "high
#   contrast between text/UI and background"). tests/test_game.gd holds every pair below to that.
# - What belongs to someone in the world is drawn at them, not in a corner: names, words, who listens
#   (Fagerholt and Lorentzon, "Beyond the HUD", 2009: spatial UI). What is left on the HUD is one plate.
# - Things arrive and leave with a short ease, never a cut, and a change answers at once
#   (Jonasson and Purho, "Juice it or lose it", 2012; Swink, "Game Feel", 2008). Kept short and small.
# - Not by colour alone: you, your listener and someone speaking to you differ in shape and motion too
#   (Game Accessibility Guidelines, "ensure no essential information is conveyed by a colour alone").
extends RefCounted

const Art := preload("res://scripts/art.gd")

# Lane 10A (Twilight Brackets): deep alpine twilight slate with pale-gold hairlines and warm ivory keycaps,
# matching Aorangi's Frame B landing screen. check_frame.py --clean holds the plate dark (mean of r, g, b under 80)
# and the caps ivory (r > 225, g > 220, 200 < b < 235); tests/test_game.gd holds both and WCAG contrast.
const PLATE := Color(0.071, 0.118, 0.173, 0.94)  # a plate: alpine twilight slate, RGB 18 30 44
const INK := Color(0.071, 0.118, 0.173)          # ... opaque
const PLATE_ALPHA := 0.94
const EDGE := Color(0.851, 0.769, 0.588, 0.52)   # a plate's rim: pale alpine gold hairline
const TEXT := Color(0.980, 0.965, 0.925)         # words on a plate: warm cream (#faf6ec)
const MUTED := Color(0.718, 0.784, 0.859)        # quieter words on a plate: alpine sky-slate (#b7c8db)
const YOU := Color(0.62, 0.88, 1.0)              # yours: whom your line goes to, your own words
const WARM := Color(0.95, 0.84, 0.56)            # toward you: someone speaking to you, an ask waiting on you
const GOOD := Color(0.56, 0.88, 0.64)            # you got something
const BAD := Color(0.97, 0.56, 0.52)             # a line not said, something gone
const PAPER := Color(0.99, 0.97, 0.91)           # a speech bubble
const PAPER_WARM := Color(1.0, 0.93, 0.68)       # ... of a line to you
const PAPER_YOU := Color(0.87, 0.94, 1.0)        # ... of your own line
const PAPER_INK := Color(0.11, 0.14, 0.19)       # words on paper
const PAPER_NAME := Color(0.32, 0.37, 0.44)      # the speaker's name on paper
const CAP_BG := Color(0.96, 0.93, 0.85, 0.97)    # a keycap: warm ivory, RGB 245 237 217
const CAP_INK := Color(0.071, 0.118, 0.173)      # its letter: alpine twilight ink
const KEY := Color(0.96, 0.93, 0.85)             # a keycap, opaque (CAP_BG)
const KEY_INK := CAP_INK
const KEY_FOOT := Color(0.54, 0.49, 0.39)        # the keycap's foot, muted warm stone

# Twilight Brackets stage tokens (3C + 3B portrait popup): bottom-docked conversation, menu, recap and pockets.
const DOCK_BG := Color(0.071, 0.118, 0.173, 0.94)
const DOCK_INK := Color(0.071, 0.118, 0.173)
const DOCK_BRACKET := Color(0.851, 0.769, 0.588) # #d9c496 pale alpine gold corner brackets & accent
const DOCK_TEXT := Color(0.980, 0.965, 0.925)    # #faf6ec warm cream dialogue
const DOCK_MUTED := Color(0.718, 0.784, 0.859)   # #b7c8db secondary copy
const DOCK_DIM := Color(0.545, 0.643, 0.749)     # #8ba4bf quiet timestamps, roles, hints
const DOCK_LINE := Color(0.851, 0.769, 0.588, 0.42)
const PORTRAIT_BG := Color(0.796, 0.714, 0.565)  # #cbb690 warm stone portrait well

const FS := 15        # body text: chat, bubbles, status (in the client's units: times --ui-scale and the screen's own)
const FS_SMALL := 13  # names, hints, keycaps
const KEYS_WRAP := 900.0  # 2026-12-20: a screen narrower than this has the keys' plate in two rows (key_rows)
const KEY_ROW := 26.0     # a row of keys in the plate: a keycap's 22 and 4 between

static var _bold: Font = null


static func contrast(a: Color, b: Color) -> float:
	## The WCAG contrast ratio of two opaque colours, 1 to 21.
	var la := _luminance(a)
	var lb := _luminance(b)
	return (maxf(la, lb) + 0.05) / (minf(la, lb) + 0.05)


static func plate_under(behind := Color.WHITE) -> Color:
	## A plate's colour as it is seen over `behind`: it lets a little of the map through. White is the worst case
	## for words on it (XAG 102: measure text over a background that changes against its least contrasting part).
	return INK.lerp(behind, 1.0 - PLATE_ALPHA)


static func _luminance(c: Color) -> float:
	var out := 0.0
	var w := [0.2126, 0.7152, 0.0722]
	for i in 3:
		var v: float = c[i]
		out += w[i] * (v / 12.92 if v <= 0.03928 else pow((v + 0.055) / 1.055, 2.4))
	return out


# The feed's own colours (inhabit_ui.gd, ctl_inhabitant.gd), which the chat's lines arrive in, and the kit's colour
# of the same meaning. They were picked for the panels' grey; on a plate two of them fall under 4.5:1 (Review of #164).
const FEED := {"#e07070": BAD, "#8a93a6": MUTED, "#f0c060": WARM, "#e0b050": WARM, "#80d080": GOOD, "#c3c8d6": MUTED,
		"#8ce6ff": YOU, "#9fb4d8": MUTED}

static var _colour_tag: RegEx = null


static func chat_line(line: String) -> String:
	## A line as the chat shows it: each colour it came in is swapped for the kit's colour of the same meaning, and
	## any other colour that wouldn't clear 4.5:1 on a plate is made the quiet one. So no line in the chat is
	## fainter than the bar, whatever wrote it.
	if _colour_tag == null:
		_colour_tag = RegEx.create_from_string("\\[color=(#[0-9a-fA-F]{6})\\]")
	var out := line
	for m in _colour_tag.search_all(line):
		var hex := m.get_string(1).to_lower()
		var to: Color = FEED.get(hex, Color.html(hex))
		if contrast(to, plate_under()) < 4.5:
			to = MUTED
		out = out.replace(m.get_string(0), "[color=#%s]" % to.to_html(false))
	return out


static func bold() -> Font:
	## The default font, emboldened: for a name or a number that should be found first.
	if _bold == null:
		var f := FontVariation.new()
		f.base_font = ThemeDB.fallback_font
		f.variation_embolden = 0.7
		_bold = f
	return _bold


static func width(text: String, fs: int, font: Font = null) -> float:
	return (font if font != null else ThemeDB.fallback_font).get_string_size(text, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x


static func box(fill: Color, edge: Color, radius := 2, border := 1, shadow := 4) -> StyleBoxFlat:
	## Clean sharp-cornered surface with a hairline edge and a quiet shadow under it over the map.
	var sb := StyleBoxFlat.new()
	sb.bg_color = fill
	sb.border_color = edge
	sb.set_border_width_all(border)
	sb.set_corner_radius_all(radius)
	sb.anti_aliasing = true
	if shadow > 0:
		sb.shadow_color = Color(0.03, 0.05, 0.09, 0.32 * fill.a)
		sb.shadow_size = shadow
		sb.shadow_offset = Vector2(0, 3)
	return sb


static func plate_box(edge := EDGE, alpha := 1.0, radius := 2) -> StyleBoxFlat:
	return box(Color(INK, PLATE_ALPHA * alpha), Color(edge, edge.a * alpha), radius)


static func plate(ci: CanvasItem, rect: Rect2, edge := EDGE, alpha := 1.0, radius := 2) -> void:
	ci.draw_style_box(plate_box(edge, alpha, radius), rect)


static func brackets(ci: CanvasItem, rect: Rect2, col := DOCK_BRACKET, inset := 8.0, arm := 14.0, thick := 2.0, alpha := 1.0) -> void:
	## Four L-shaped corner brackets inset inside `rect`: the signature Twilight Brackets frame, no heavy box edge.
	var c := Color(col, col.a * alpha)
	var l := rect.position.x + inset
	var r := rect.end.x - inset
	var t := rect.position.y + inset
	var b := rect.end.y - inset
	var a := minf(arm, minf((r - l) * 0.35, (b - t) * 0.35))
	if a <= 1.0:
		return
	ci.draw_line(Vector2(l, t), Vector2(l + a, t), c, thick)
	ci.draw_line(Vector2(l, t), Vector2(l, t + a), c, thick)
	ci.draw_line(Vector2(r - a, t), Vector2(r, t), c, thick)
	ci.draw_line(Vector2(r, t), Vector2(r, t + a), c, thick)
	ci.draw_line(Vector2(l, b), Vector2(l + a, b), c, thick)
	ci.draw_line(Vector2(l, b - a), Vector2(l, b), c, thick)
	ci.draw_line(Vector2(r - a, b), Vector2(r, b), c, thick)
	ci.draw_line(Vector2(r, b - a), Vector2(r, b), c, thick)


static func dock_box(pad_x := 28.0, pad_y := 22.0, alpha := 1.0) -> StyleBoxFlat:
	## Deep alpine-slate stage surface with zero continuous border (framed by brackets()) and airy padding.
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(DOCK_INK, DOCK_BG.a * alpha)
	sb.set_border_width_all(0)
	sb.set_corner_radius_all(0)
	sb.content_margin_left = pad_x
	sb.content_margin_right = pad_x
	sb.content_margin_top = pad_y
	sb.content_margin_bottom = pad_y
	sb.shadow_color = Color(0.035, 0.063, 0.102, 0.44 * alpha)
	sb.shadow_size = 16
	sb.shadow_offset = Vector2(0, 8)
	return sb


static func _verb_style(underlined: bool, subtle := false) -> StyleBoxFlat:
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0, 0, 0, 0)
	sb.set_border_width_all(0)
	if underlined:
		sb.border_width_bottom = 2
		sb.border_color = DOCK_BRACKET if not subtle else Color(DOCK_BRACKET, 0.55)
	sb.content_margin_left = 2
	sb.content_margin_right = 2
	sb.content_margin_top = 3
	sb.content_margin_bottom = 4
	return sb


static func verb_button(label: String, highlight := false, align := HORIZONTAL_ALIGNMENT_RIGHT) -> Button:
	## A borderless command verb on a twilight surface: warm pale-gold underline on hover/highlight, never takes keys.
	var b := Button.new()
	b.text = label
	b.focus_mode = Control.FOCUS_NONE
	b.alignment = align
	b.flat = false
	b.add_theme_stylebox_override("normal", _verb_style(highlight))
	b.add_theme_stylebox_override("hover", _verb_style(true))
	b.add_theme_stylebox_override("pressed", _verb_style(true))
	b.add_theme_stylebox_override("disabled", _verb_style(false))
	b.add_theme_stylebox_override("focus", _verb_style(highlight))
	b.add_theme_color_override("font_color", DOCK_TEXT if highlight else DOCK_MUTED)
	b.add_theme_color_override("font_hover_color", DOCK_TEXT)
	b.add_theme_color_override("font_pressed_color", DOCK_BRACKET)
	b.add_theme_color_override("font_focus_color", DOCK_TEXT)
	b.add_theme_color_override("font_disabled_color", Color(DOCK_DIM, 0.5))
	b.add_theme_font_size_override("font_size", FS_SMALL + 1)
	if highlight:
		b.add_theme_font_override("font", bold())
	return b


static func dock_ink(line: String) -> String:
	## A feed line's colours mapped for a dark twilight stage (keeps WCAG >= 4.5:1 over DOCK_BG).
	var out := line
	for pair in [["#80d080", GOOD], ["#e07070", BAD], ["#e0b050", WARM], ["#f0c060", WARM],
			["#8a93a6", DOCK_MUTED], ["#c3c8d6", DOCK_MUTED], ["#8ce6ff", YOU], ["#9fb4d8", DOCK_MUTED]]:
		out = out.replace("[color=%s]" % pair[0], "[color=#%s]" % (pair[1] as Color).to_html(false))
	return out


static func text(ci: CanvasItem, at: Vector2, s: String, fs := FS, col := TEXT, font: Font = null) -> float:
	## One line with its baseline at `at.y`; returns its width.
	var f := font if font != null else ThemeDB.fallback_font
	ci.draw_string(f, at, s, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, col)
	return f.get_string_size(s, HORIZONTAL_ALIGNMENT_LEFT, -1, fs).x


static func tag(ci: CanvasItem, centre_top: Vector2, s: String, fs := FS_SMALL, col := TEXT, edge := EDGE, alpha := 1.0,
		font: Font = null) -> Rect2:
	## A small plate with one line, centred on `centre_top.x` with its top at `centre_top.y`; returns its rect.
	var w := width(s, fs, font)
	var rect := Rect2(centre_top - Vector2(w / 2.0 + 7, 0), Vector2(w + 14, fs + 8))
	ci.draw_style_box(box(Color(INK, PLATE_ALPHA * alpha), Color(edge, edge.a * alpha), 5, 1, 0), rect)
	text(ci, rect.position + Vector2(7, fs + 2), s, fs, Color(col, col.a * alpha), font)
	return rect


static func keycap(ci: CanvasItem, at: Vector2, key: String, alpha := 1.0) -> float:
	## A key as a key: a light cap with a darker foot, its letter in ink. `at` is its top left; returns its width.
	var fs := FS_SMALL - 1
	var w := maxf(width(key, fs, bold()) + 12.0, 22.0)
	var cap := Rect2(at, Vector2(w, 20))
	var foot := StyleBoxFlat.new()
	foot.bg_color = Color(KEY_FOOT, alpha)
	foot.set_corner_radius_all(5)
	ci.draw_style_box(foot, Rect2(at + Vector2(0, 2), cap.size))
	var top := StyleBoxFlat.new()
	top.bg_color = Color(KEY, alpha)
	top.set_corner_radius_all(5)
	ci.draw_style_box(top, cap)
	ci.draw_string(bold(), at + Vector2((w - width(key, fs, bold())) / 2.0, 15), key, HORIZONTAL_ALIGNMENT_LEFT, -1, fs, Color(KEY_INK, alpha))
	return w


static func keys_width(pairs: Array) -> float:
	var w := 0.0
	for p in pairs:
		w += maxf(width(str(p[0]), FS_SMALL - 1, bold()) + 12.0, 22.0) + 7.0 + width(str(p[1]), FS_SMALL) + 18.0
	return w - 18.0


static func key_rows(pairs: Array, view_w: float) -> Array:
	## The keys' plate's rows (2026-12-20): one, or on a screen narrower than KEYS_WRAP, five keys or more in two (walk,
	## act and talk over the map and the journal), the plate two thirds as wide, so the pockets strip beside it at the
	## foot keeps its whole width and never lies over it.
	if view_w >= KEYS_WRAP or pairs.size() < 5:
		return [pairs]
	return [pairs.slice(0, 3), pairs.slice(3)]


static func keys_plate(rows: Array) -> Vector2:
	## The keys' plate holding these rows: the widest and 12 pixels a side; 32 tall, and KEY_ROW more a row past the first.
	var w := 0.0
	for r in rows:
		w = maxf(w, keys_width(r))
	return Vector2(w + 24.0, 32.0 + KEY_ROW * float(maxi(rows.size() - 1, 0)))


static func keys(ci: CanvasItem, at: Vector2, pairs: Array, alpha := 1.0) -> void:
	## A row of [key, what it does] from `at` (its top left): "Enter" talk, "WASD" walk.
	var x := at.x
	for p in pairs:
		x += keycap(ci, Vector2(x, at.y), str(p[0]), alpha) + 7.0
		x += text(ci, Vector2(x, at.y + 15), str(p[1]), FS_SMALL, Color(TEXT, alpha)) + 18.0


static func icon(ci: CanvasItem, name: String, at: Vector2, px := 16.0, mod := Color.WHITE) -> void:
	## One of make_art.py's small pictures with its top left at `at`; nothing if the art is missing.
	var t := Art.tex(name)
	if t != null:
		ci.draw_texture_rect(t, Rect2(at, Vector2(px, px)), false, mod)


static func ring(ci: CanvasItem, feet: Vector2, r: float, col: Color, thick := 2.0, fill := 0.0) -> void:
	## A ring lying on the ground around someone's feet (an ellipse: the ground is seen from above and ahead).
	ci.draw_set_transform(feet, 0.0, Vector2(1.0, 0.5))
	if fill > 0.0:
		ci.draw_circle(Vector2.ZERO, r, Color(col, col.a * fill))
	ci.draw_arc(Vector2.ZERO, r, 0.0, TAU, 40, col, thick, true)
	ci.draw_set_transform(Vector2.ZERO)


static func ease_out(t: float) -> float:
	t = clampf(t, 0.0, 1.0)
	return 1.0 - pow(1.0 - t, 3.0)


static func ease_back(t: float) -> float:
	## Out past the end and back: what makes a thing pop in instead of appearing (Juice it or lose it).
	t = clampf(t, 0.0, 1.0)
	return 1.0 + 2.70158 * pow(t - 1.0, 3.0) + 1.70158 * pow(t - 1.0, 2.0)


# Lane 4 slice C: the warm paper the conversation, the journal, the village map and the menu sit on (parchment
# and timber), and the chips on it: words you can press. Ink on paper keeps the plates' 4.5:1 contrast.
const PARCHMENT := Color(0.96, 0.91, 0.79)        # paper
const PARCHMENT_EDGE := Color(0.47, 0.32, 0.18)   # its timber frame
const PARCHMENT_INK := Color(0.22, 0.15, 0.1)     # words on paper
const PARCHMENT_MUTED := Color(0.42, 0.33, 0.25)  # the quieter words on paper: a time, a hint
const PARCHMENT_GOOD := Color(0.18, 0.45, 0.2)    # on paper: kept, got
const PARCHMENT_BAD := Color(0.62, 0.18, 0.14)    # on paper: broken, gone
const PARCHMENT_WARM := Color(0.55, 0.34, 0.04)   # on paper: due soon, waiting on you
const CHIP := Color(0.99, 0.85, 0.55)             # a chip
const CHIP_HOVER := Color(1.0, 0.9, 0.66)
const CHIP_INK := Color(0.27, 0.16, 0.07)


static func parchment_flat(radius := 10) -> StyleBoxFlat:
	## Paper in a timber frame, drawn flat: for where the parchment picture is missing, or a plain panel.
	var sb := box(PARCHMENT, PARCHMENT_EDGE, radius, 3, 8)
	sb.shadow_color = Color(0, 0, 0, 0.35)
	sb.set_content_margin_all(16)
	return sb


static func parchment_panel() -> StyleBox:
	## The paper every slice-C surface is: the parchment picture as a nine-slice, else parchment_flat().
	return Art.parchment_box() if Art.tex("parchment") != null else parchment_flat()


static func chip_box(hover := false, pressed := false) -> StyleBoxFlat:
	## A chip: a warm pill with a darker foot, so it reads as something to press.
	var sb := box(CHIP_HOVER if hover else CHIP, Color(PARCHMENT_EDGE, 0.8), 12, 1, 0)
	if pressed:
		sb.bg_color = CHIP.darkened(0.12)
	sb.border_width_bottom = 3
	sb.content_margin_left = 12
	sb.content_margin_right = 12
	sb.content_margin_top = 5
	sb.content_margin_bottom = 5
	return sb


static func chip(text: String) -> Button:
	## A chip button that never takes the keys (Enter stays the chat's, WASD your feet's).
	var b := Button.new()
	b.text = text
	b.focus_mode = Control.FOCUS_NONE
	b.add_theme_stylebox_override("normal", chip_box())
	b.add_theme_stylebox_override("hover", chip_box(true))
	b.add_theme_stylebox_override("pressed", chip_box(false, true))
	b.add_theme_stylebox_override("disabled", chip_box())
	for k in ["font_color", "font_hover_color", "font_pressed_color", "font_focus_color"]:
		b.add_theme_color_override(k, CHIP_INK)
	b.add_theme_color_override("font_disabled_color", Color(CHIP_INK, 0.45))
	b.add_theme_font_size_override("font_size", FS_SMALL + 1)
	return b


static func ink(line: String) -> String:
	## A feed line's colours (made for the dark plates) as the same meanings in ink that reads on paper.
	var out := line
	for pair in [["#80d080", PARCHMENT_GOOD], ["#e07070", PARCHMENT_BAD], ["#e0b050", PARCHMENT_WARM], ["#f0c060", PARCHMENT_WARM],
			["#8a93a6", PARCHMENT_MUTED], ["#c3c8d6", PARCHMENT_MUTED]]:
		out = out.replace("[color=%s]" % pair[0], "[color=#%s]" % (pair[1] as Color).to_html(false))
	return out
