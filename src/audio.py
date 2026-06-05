import os
import pygame

_BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOUND_DIR = os.path.join(_BASE, "assets", "sounds")
MUSIC_DIR = os.path.join(_BASE, "assets", "music")


class AudioManager:
    def __init__(self):
        self._sounds: dict = {}
        self._music_file: str | None = None
        self._sfx_vol: float = 0.8
        self._music_vol: float = 0.5
        self._muted: bool = False
        self._ok: bool = False

        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)
            self._ok = True
        except Exception:
            pass

        if self._ok:
            self._load_sounds()
            self._find_music()

    def _load_sounds(self):
        names = ["click", "error", "complete", "hint", "note", "undo"]
        for name in names:
            for ext in (".wav", ".ogg"):
                path = os.path.join(SOUND_DIR, name + ext)
                if os.path.exists(path):
                    try:
                        self._sounds[name] = pygame.mixer.Sound(path)
                    except Exception:
                        pass
                    break

    def _find_music(self):
        if not os.path.isdir(MUSIC_DIR):
            return
        for filename in sorted(os.listdir(MUSIC_DIR)):
            if filename.lower().endswith((".ogg", ".mp3", ".wav")):
                self._music_file = os.path.join(MUSIC_DIR, filename)
                break

    def play(self, name: str):
        if not self._ok or self._muted:
            return
        snd = self._sounds.get(name)
        if snd:
            snd.set_volume(self._sfx_vol)
            snd.play()

    def start_music(self):
        if not self._ok or not self._music_file:
            return
        try:
            pygame.mixer.music.load(self._music_file)
            pygame.mixer.music.set_volume(0.0 if self._muted else self._music_vol)
            pygame.mixer.music.play(-1)
        except Exception:
            pass

    def stop_music(self):
        if self._ok:
            try:
                pygame.mixer.music.stop()
            except Exception:
                pass

    def set_music_vol(self, vol: float):
        self._music_vol = max(0.0, min(1.0, vol))
        if self._ok and not self._muted:
            try:
                pygame.mixer.music.set_volume(self._music_vol)
            except Exception:
                pass

    def set_sfx_vol(self, vol: float):
        self._sfx_vol = max(0.0, min(1.0, vol))

    def set_muted(self, muted: bool):
        self._muted = muted
        if self._ok:
            try:
                pygame.mixer.music.set_volume(0.0 if muted else self._music_vol)
            except Exception:
                pass

    def apply_settings(self, settings: dict):
        self.set_music_vol(settings.get("music_vol", 0.5))
        self.set_sfx_vol(settings.get("sfx_vol", 0.8))
        self.set_muted(settings.get("muted", False))
