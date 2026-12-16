"""Screenshots are taken at the screen's resolution and shrunk in the bot: asking Chrome to shrink them made
the page redraw at half size on every shot (the game flickered on a Retina screen)."""

import numpy as np

from firebot_web.browser.session import GameSession, CanvasBox, to_css_pixels


def test_a_retina_shot_is_shrunk_to_css_pixels():
    img = np.zeros((1440, 2560, 3), np.uint8)
    img[:, 1280:] = 200
    out = to_css_pixels(img, 1280, 720)
    assert out.shape == (720, 1280, 3)
    assert out[0, 639].max() == 0 and out[0, 640].min() == 200


def test_a_shot_already_in_css_pixels_is_kept():
    img = np.zeros((720, 1280, 3), np.uint8)
    assert to_css_pixels(img, 1280, 720) is img


def test_chrome_is_not_asked_to_shrink_the_shot():
    import cv2
    asked = {}

    class Page:
        def screenshot(self, **kw):
            asked.update(kw)
            return cv2.imencode(".png", np.zeros((1440, 2560, 3), np.uint8))[1].tobytes()

    s = GameSession(None, Page())
    s._locate = lambda: CanvasBox(None, 10, 20, 1280, 720)
    assert s.screenshot().shape == (720, 1280, 3)
    assert asked["scale"] == "device" and asked["caret"] == "initial"
