# config/shared/default.cfg as Leaf's boards get it. The TrimUI builds use that
# file as it is and bind their one pad by hand (mode 0). Leaf maps every pad by
# its name from InputAutoCfg.ini (mode 2), since a wireless one can be the first.
/^\[/ { port = ($0 ~ /^\[Input-SDL-Control[1-4]\]$/); first = ($0 == "[Input-SDL-Control1]") }
port && $0 == "mode = 0" { $0 = "mode = 2" }
first && /^name = / { $0 = "name = \"Leaf Gamepad\"" }
{ print }
