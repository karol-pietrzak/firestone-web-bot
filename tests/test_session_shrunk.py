"""A page laid out far smaller than its window is reloaded once (2026-12-11: 640x360 in a 1340x949 window)."""

from firebot_web.browser.session import GameSession


class Page:
    def __init__(self, size):
        self.size, self.reloads = size, 0

    def evaluate(self, js):
        return self.size

    def reload(self, wait_until=None):
        self.reloads += 1
        self.size = [1340, 862, 1340, 949]

    def wait_for_timeout(self, ms):
        pass


def session(page):
    s = GameSession.__new__(GameSession)
    s.page, s._canvas = page, None
    s.press_play = lambda: False
    s.find_canvas = lambda: object()
    return s


def test_reloads_a_shrunk_page_once():
    page = Page([640, 360, 1340, 949])
    s = session(page)
    assert s._reload_if_shrunk() and page.reloads == 1
    page.size = [640, 360, 1340, 949]
    assert not s._reload_if_shrunk() and page.reloads == 1          # not again within 10 minutes


def test_a_normal_page_is_left_alone():
    page = Page([1340, 862, 1340, 949])
    assert not session(page)._reload_if_shrunk() and page.reloads == 0
