# Chrome throttles timers and stops drawing in windows it thinks nobody can see. A Unity WebGL game is
# driven by requestAnimationFrame, so without these it freezes as soon as another window covers it.
BACKGROUND_FLAGS = [
    "--disable-background-timer-throttling",
    "--disable-backgrounding-occluded-windows",
    "--disable-renderer-backgrounding",
    "--disable-features=CalculateNativeWinOcclusion,IntensiveWakeUpThrottling",
    "--autoplay-policy=no-user-gesture-required",
]
