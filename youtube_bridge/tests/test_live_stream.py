"""Unit tests for progressive live streaming and caching."""
import asyncio
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from bridge import Bridge, BridgeError

ID = "3VaZ-4AG-f0"
INFO = {"id": ID, "title": "Long Mix", "uploader": "DJ", "duration": 3600}


class FakeStdout:
    def __init__(self, chunks):
        self._chunks = list(chunks)

    async def read(self, _size):
        if not self._chunks:
            return b""
        item = self._chunks.pop(0)
        if asyncio.iscoroutine(item):
            return await item
        return item


class FakeStderr:
    def __init__(self, data=b""):
        self._data = data

    async def read(self):
        return self._data


class FakeProc:
    def __init__(self, chunks=(), returncode=0, stderr=b""):
        self.stdout = FakeStdout(chunks)
        self.stderr = FakeStderr(stderr)
        self.returncode = None
        self._final_rc = returncode
        self.pid = 99999

    def kill(self):
        self.returncode = -9

    async def wait(self):
        if self.returncode is None:
            self.returncode = self._final_rc
        return self.returncode


class LiveStreamTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.bridge = Bridge({"username": "youtube", "password": "test-password"}, Path(self.temp.name))
        self.bridge.put(INFO)

    async def asyncTearDown(self):
        self.bridge.db.close()
        self.temp.cleanup()

    async def test_live_stream_yields_progressively_and_caches(self):
        gate = asyncio.Event()

        async def second_chunk():
            await gate.wait()
            return b"MP3-CHUNK-2"

        yt_proc = FakeProc(returncode=0)
        ff_proc = FakeProc(chunks=[b"ID3-CHUNK-1", second_chunk()], returncode=0)

        async def fake_pipeline(_item_id):
            return yt_proc, ff_proc

        self.bridge._spawn_live_pipeline = fake_pipeline
        self.bridge.readers[ID] = 1
        stream = await self.bridge.open_live_stream(ID)
        self.assertIsNotNone(stream)

        first = await anext(stream)
        self.assertEqual(first, b"ID3-CHUNK-1")
        # Cache file is not finalized until the full stream finishes.
        self.assertFalse((self.bridge.cache / f"{ID}.mp3").exists())

        gate.set()
        rest = [chunk async for chunk in stream]
        self.assertEqual(rest, [b"MP3-CHUNK-2"])
        self.assertEqual((self.bridge.cache / f"{ID}.mp3").read_bytes(), b"ID3-CHUNK-1MP3-CHUNK-2")
        self.assertEqual(self.bridge.readers, {})
        self.assertEqual(self.bridge.foreground_audio, {})

    async def test_live_stream_failure_raises_bridge_error_and_cleans_up(self):
        yt_proc = FakeProc(returncode=1, stderr=b"ERROR: Video unavailable")
        ff_proc = FakeProc(chunks=[], returncode=1)

        async def fake_pipeline(_item_id):
            return yt_proc, ff_proc

        self.bridge._spawn_live_pipeline = fake_pipeline
        with self.assertRaises(BridgeError) as ctx:
            await self.bridge.open_live_stream(ID)
        self.assertIn("unavailable", str(ctx.exception).lower())
        self.assertEqual(self.bridge.foreground_audio, {})
