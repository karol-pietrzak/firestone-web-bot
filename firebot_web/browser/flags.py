import sys

# Chrome throttles timers and stops drawing in windows it thinks nobody can see. A Unity WebGL game is
# driven by requestAnimationFrame, so without these it freezes as soon as another window covers it.
BACKGROUND_FLAGS = [
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-features=CalculateNativeWinOcclusion,IntensiveWakeUpThrottling",
    "--autoplay-policy=no-user-gesture-required",
]

# On a Mac, Chrome draws frames only while a display is on: with the displays asleep (idle, a locked screen, a
# closed lid with external monitors) the game stops and every screenshot times out. Without the frame-rate limit
# Chrome keeps drawing on its own timer (tested 2026-12-13: 0 frames with the displays off before, ~830 in 3 s
# after). The page script (session.py) holds the game to 60 frames a second, so it costs no more than before.
if sys.platform == "darwin":
    BACKGROUND_FLAGS.append("--disable-frame-rate-limit")
