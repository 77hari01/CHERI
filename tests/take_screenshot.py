import mss
import mss.tools

with mss.mss() as s:
    shot = s.grab(s.monitors[1])
    mss.tools.to_png(shot.rgb, shot.size, output="data/screen.png")
print("saved data/screen.png")