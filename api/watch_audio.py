"""Bounded, short-lived fragments of an authenticated Watch dictation."""
import threading
import time


class Recordings:
    def __init__(self):
        self.clips = {}
        self.lock = threading.Lock()
        self.timer = None

    def _expire(self):
        now = time.monotonic()
        for key in [key for key, clip in self.clips.items() if now - clip["at"] >= 90]:
            del self.clips[key]

    def _sweep(self):
        with self.lock:
            self._expire()
            self.timer = None
            self._schedule()

    def _schedule(self):
        if self.clips and self.timer is None:
            self.timer = threading.Timer(90, self._sweep)
            self.timer.daemon = True
            self.timer.start()

    def append(self, key, index, data, suffix):
        with self.lock:
            self._expire()
            clip = self.clips.get(key)
            if not (0 < len(data) <= 256 * 1024) or not 0 <= index < 128 or suffix not in ('.webm', '.ogg', '.mp4', '.pcm'):
                raise ValueError("Invalid audio fragment")
            if clip is None:
                if index or len(self.clips) >= 32 or sum(k[0] == key[0] for k in self.clips) >= 3:
                    raise ValueError("Recording unavailable")
                clip = {"audio": bytearray(), "count": 0, "type": suffix, "at": time.monotonic()}
                self.clips[key] = clip
                self._schedule()
            if index != clip["count"] or suffix != clip["type"] or len(clip["audio"]) + len(data) > 2 * 1024 * 1024:
                raise ValueError("Audio fragments do not match")
            clip["audio"].extend(data)
            clip["count"] += 1
            clip["at"] = time.monotonic()

    def read(self, key, count, final):
        with self.lock:
            self._expire()
            clip = self.clips.get(key)
            if clip is None or not 0 < count <= clip["count"] or (final and count != clip["count"]):
                raise ValueError("Recording incomplete")
            if final:
                del self.clips[key]
            return bytes(clip["audio"]), clip["type"]

    def cancel(self, key):
        with self.lock:
            self.clips.pop(key, None)


recordings = Recordings()
preview_slot = threading.BoundedSemaphore(1)
