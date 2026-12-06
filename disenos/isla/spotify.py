"""Sesión multimedia de Spotify en Windows. Todas las llamadas WinRT se hacen fuera de Qt GUI."""
import asyncio
import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from queue import Empty, Queue

from PyQt6.QtCore import QThread, pyqtSignal


@dataclass(frozen=True)
class Track:
    title: str
    artist: str
    source: str = ""
    playing: bool = False
    elapsed: float = 0
    duration: float = 0
    cover: bytes = b""
    previous: bool = False
    toggle: bool = False
    next: bool = False


def spotify_session(sessions):
    for session in sessions:
        app = session.source_app_user_model_id.casefold()
        if app == "spotify.exe" or app.endswith("\\spotify.exe") or app.startswith("spotifyab.spotifymusic_"):
            return session
    return None


async def artwork(thumbnail):
    if not thumbnail:
        return b""
    from winrt.windows.storage.streams import DataReader
    try:
        with await thumbnail.open_read_async() as stream:
            if 0 < stream.size <= 4_000_000:
                with DataReader(stream.get_input_stream_at(0)) as reader:
                    data = bytearray(await reader.load_async(stream.size))
                    reader.read_bytes(data)
                    return bytes(data)
    except (OSError, ValueError, RuntimeError):
        pass
    return b""


class SpotifySession(QThread):
    updated = pyqtSignal(object, str)
    rejected = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.commands = Queue()
        self.cover_key = None
        self.cover = b""

    def control(self, source, action):
        self.commands.put((source, action))

    def shutdown(self):
        self.requestInterruption()
        self.commands.put(None)
        self.wait()

    def run(self):
        try:
            from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
            init_apartment(ApartmentType.MULTI_THREADED)
            try:
                asyncio.run(self.follow())
            finally:
                uninit_apartment()
        except Exception:
            # Una excepción sin capturar al salir de QThread.run termina el proceso Qt.
            logging.getLogger(__name__).exception("No se pudo seguir la sesión multimedia")
            self.updated.emit(None, "Controles multimedia no disponibles")

    async def follow(self):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
        manager = command = None
        while not self.isInterruptionRequested():
            try:
                if manager is None:
                    manager = await asyncio.wait_for(Manager.request_async(), 2)
                session = spotify_session(manager.get_sessions())
                if command:
                    source, action = command
                    if session is None or session.source_app_user_model_id != source:
                        self.rejected.emit("La sesión de Spotify ha cambiado")
                    else:
                        method = getattr(session, f"try_{action}_async")
                        if not await asyncio.wait_for(method(), 2):
                            self.rejected.emit("Spotify no aceptó el control")
                if session:
                    track = await asyncio.wait_for(self.read(session), 2)
                    self.updated.emit(track, "")
                else:
                    self.cover_key, self.cover = None, b""
                    self.updated.emit(None, "Abre Spotify en este equipo")
            except (OSError, TimeoutError, RuntimeError, ValueError):
                manager = None
                self.updated.emit(None, "Esperando conexión con Spotify")
                if command:
                    self.rejected.emit("Spotify no respondió al control")
            try:
                command = self.commands.get(timeout=1.5)
            except Empty:
                command = None

    async def read(self, session):
        from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionPlaybackStatus as Status
        meta = await session.try_get_media_properties_async()
        key = (session.source_app_user_model_id, meta.title, meta.artist, meta.album_title)
        if self.cover_key != key or (not self.cover and meta.thumbnail):
            self.cover = await artwork(meta.thumbnail)
            self.cover_key = key
        info = session.get_playback_info()
        playing = info.playback_status == Status.PLAYING
        controls = info.controls
        timeline = session.get_timeline_properties()
        elapsed = (timeline.position - timeline.start_time).total_seconds()
        duration = max(0, (timeline.end_time - timeline.start_time).total_seconds())
        updated = timeline.last_updated_time
        if playing and duration and updated.year > 1970:
            elapsed += max(0, datetime.now(timezone.utc).timestamp() - updated.timestamp())
        return Track(meta.title or "Spotify", meta.artist, key[0], playing,
                     min(duration, max(0, elapsed)), duration, self.cover,
                     controls.is_previous_enabled,
                     controls.is_pause_enabled if playing else controls.is_play_enabled,
                     controls.is_next_enabled)
