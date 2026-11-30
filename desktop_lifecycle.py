"""Never wait for WebView JavaScript from a synchronous native closing event."""
import logging
import queue
import threading


class CloseController:
    def __init__(self, window, is_busy, notify_busy, timeout=3):
        self.window, self.is_busy, self.notify_busy = window, is_busy, notify_busy
        self.timeout = timeout
        self.approved = False
        self.pending = False
        self._lock = threading.Lock()

    def on_closing(self):
        with self._lock:
            if self.approved:
                return True
            if not self.pending:
                self.pending = True
                threading.Thread(target=self._check, daemon=True).start()
        # Release the native event immediately so WebView can service JS/dialogs.
        return False

    def _check(self):
        try:
            if self.is_busy():
                self.notify_busy()
                return
            result = queue.Queue(maxsize=1)
            def inspect():
                try:
                    result.put(bool(self.window.evaluate_js('Boolean(window.clipDirty || window.captionDirty)')))
                except Exception:
                    logging.exception('Could not check unsaved edits')
                    result.put(None)
            threading.Thread(target=inspect, daemon=True).start()
            try:
                dirty = result.get(timeout=self.timeout)
            except queue.Empty:
                dirty = None
            if dirty is not False:
                message = ('Discard unsaved edits and close Local Clipping Studio?' if dirty else
                           'The editor did not answer. Close Local Clipping Studio? Unsaved edits may be lost.')
                if not self.window.create_confirmation_dialog('Close Local Clipping Studio', message):
                    return
            self.approved = True
            self.window.destroy()
        except Exception:
            logging.exception('Could not close the desktop window')
            self.approved = False
        finally:
            self.pending = False
