# Live mode with the whole village in view: the timeline follows the newest tick unless the slider is dragged
# back, play/pause runs or holds the world, and a fire can be sent at a family.
extends "res://scripts/ctl.gd"


func setup(_args: Dictionary) -> void:
	ui["fire"].pressed.connect(func(): ui["status"].text = "sent " + client.fire(int(ui["family"].value)))


func process(_delta: float) -> void:
	client.poll()
	ui["family"].max_value = maxi(0, model.families.size() - 1)


func on_ack(m: Dictionary) -> void:
	ui["status"].text = "intent %s: %s" % [m["id"], m["status"]]
