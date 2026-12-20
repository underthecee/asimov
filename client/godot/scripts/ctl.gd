# What main.gd asks of the controller the launch picked: playback (a recorded world), god (a live world seen whole)
# or inhabitant (a live world as one villager). main.gd owns the window, the bar along the bottom and each frame;
# a controller owns its mode's state and widgets; map_view.gd draws. What is written here is a live world's way.
extends Node

const WorldModel := preload("res://scripts/world_model.gd")
const LiveClient := preload("res://scripts/live_client.gd")

var model: WorldModel
var client: LiveClient = null
var ui := {}                # main.gd's widgets by name; a controller adds its own
var follow := true          # live mode: the view follows the newest tick
var scrub_tick := 0


func setup(_args: Dictionary) -> void:
	pass


func layout(_width: float) -> void:
	pass


func process(_delta: float) -> void:
	pass


func unhandled_input(_ev: InputEvent) -> void:
	pass


func on_ack(_m: Dictionary) -> void:
	pass


func toggle_play() -> void:
	client.control("run" if client.paused else "pause")


func scrub(v: float) -> void:
	follow = int(v) >= client.view_tick
	scrub_tick = int(v)


func tick_shown() -> float:
	return client.display_tick() if follow else float(scrub_tick)


func typing() -> bool:
	var f := get_viewport().gui_get_focus_owner()
	return f is LineEdit or f is TextEdit


func left_typing() -> void:
	## Esc just took the keys from a box being typed in (main.gd _input): what the box was in may go with them.
	pass
