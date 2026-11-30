import threading
import time
import unittest
from desktop_lifecycle import CloseController


class FakeWindow:
    def __init__(self, dirty=False, confirm=True, block=None):
        self.dirty, self.confirm, self.block = dirty, confirm, block
        self.destroyed = threading.Event()
        self.prompted = threading.Event()
        self.js_thread = None

    def evaluate_js(self, code):
        self.js_thread = threading.get_ident()
        if self.block:
            self.block.wait(1)
        return self.dirty

    def create_confirmation_dialog(self, *args):
        self.prompted.set()
        return self.confirm

    def destroy(self):
        self.destroyed.set()


class DesktopCloseTests(unittest.TestCase):
    def test_close_does_not_wait_for_javascript_on_window_thread(self):
        release = threading.Event(); window=FakeWindow(block=release)
        controller=CloseController(window,lambda:False,lambda:None)
        started=time.monotonic()
        self.assertFalse(controller.on_closing())
        self.assertLess(time.monotonic()-started,.1)
        release.set()
        self.assertTrue(window.destroyed.wait(1))
        self.assertNotEqual(window.js_thread,threading.get_ident())
        self.assertTrue(controller.on_closing())

    def test_unsaved_edits_can_cancel_close(self):
        window=FakeWindow(dirty=True,confirm=False)
        controller=CloseController(window,lambda:False,lambda:None)
        controller.on_closing()
        self.assertTrue(window.prompted.wait(1))
        self.assertFalse(window.destroyed.is_set())

    def test_unresponsive_javascript_has_bounded_fallback(self):
        release=threading.Event();window=FakeWindow(block=release)
        controller=CloseController(window,lambda:False,lambda:None,timeout=.02)
        controller.on_closing()
        self.assertTrue(window.destroyed.wait(1))
        release.set()

    def test_busy_job_keeps_window_responsive(self):
        notice=threading.Event();window=FakeWindow()
        controller=CloseController(window,lambda:True,notice.set)
        self.assertFalse(controller.on_closing())
        self.assertTrue(notice.wait(1))
        self.assertFalse(window.destroyed.is_set())
