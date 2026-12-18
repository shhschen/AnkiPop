"""Play an mp3 preview without pulling in a media library.

Windows ships MCI (winmm), which plays mp3 through one string command.
`winsound` cannot: it only handles wav. Using MCI keeps the dependency
count at zero, which is the whole point of this project's install story.
"""

import ctypes
import os
import tempfile
import threading

_winmm = ctypes.WinDLL("winmm")
_winmm.mciSendStringW.argtypes = [ctypes.c_wchar_p, ctypes.c_wchar_p,
                                  ctypes.c_uint, ctypes.c_void_p]

_lock = threading.Lock()
_alias = "ankipop_preview"
_tempfiles = []


def _mci(command):
    return _winmm.mciSendStringW(command, None, 0, None)


def _stop():
    _mci("stop %s" % _alias)
    _mci("close %s" % _alias)


def play_bytes(data):
    """Write mp3 bytes to a temp file and play them. Returns None on success,
    otherwise a short message explaining what went wrong."""
    if not data:
        return "no audio"
    with _lock:
        _stop()
        handle, path = tempfile.mkstemp(prefix="ankipop_", suffix=".mp3")
        try:
            with os.fdopen(handle, "wb") as fh:
                fh.write(data)
        except OSError as exc:
            return str(exc)
        _tempfiles.append(path)
        # "mpegvideo" is the MCI device that handles mp3; the quotes matter
        # because temp paths can contain spaces.
        if _mci('open "%s" type mpegvideo alias %s' % (path, _alias)):
            return "Windows could not open the audio file"
        if _mci("play %s" % _alias):
            return "Windows could not play the audio file"
    return None


def cleanup():
    with _lock:
        _stop()
        while _tempfiles:
            try:
                os.unlink(_tempfiles.pop())
            except OSError:
                pass
