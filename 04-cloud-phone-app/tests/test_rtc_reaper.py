"""Recovery cannot allocate a replacement or report unconfirmed cleanup."""
import asyncio
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
import sys
from unittest.mock import AsyncMock, patch

PATH = Path(__file__).resolve().parents[1] / "src/overlay/gateway/src/videobridge_gateway/adapters/rtc_reaper.py"
spec = importlib.util.spec_from_file_location("rtc_reaper", PATH)
reaper = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reaper)


class Peer:
    def __init__(self):
        self.connectionState = "new"
        self.localDescription = SimpleNamespace(sdp="local answer")
        self.closed = asyncio.Event()
        self.handler = None
        self.candidates = []

    def on(self, event):
        def register(handler):
            self.handler = handler
            return handler
        return register

    async def setRemoteDescription(self, desc):
        self.remote = desc

    async def createAnswer(self):
        return self.localDescription

    async def setLocalDescription(self, desc):
        pass

    async def addIceCandidate(self, value):
        self.candidates.append(value)

    async def close(self):
        self.connectionState = "closed"
        self.closed.set()


class Bridge:
    def __init__(self, peer, terminal=True, connect=True):
        self.peer = peer
        self.terminal = terminal
        self.connect = connect
        self.sent = []
        self.reader_closed = False

    async def send(self, guid, text):
        self.sent.append((guid, json.loads(text)))
        if self.connect:
            self.peer.connectionState = "connected"
            await self.peer.handler()

    async def messages(self, guid):
        try:
            await self.peer.closed.wait()
            if self.terminal:
                yield json.dumps({"bye": "disconnected"})
            else:
                await asyncio.Event().wait()
        finally:
            self.reader_closed = True


class Recovery(unittest.IsolatedAsyncioTestCase):
    def setup(self, **kwargs):
        peer = Peer()
        bridge = Bridge(peer, **kwargs)
        rtc = (peer, lambda **kw: SimpleNamespace(**kw), lambda raw: SimpleNamespace(raw=raw))
        return peer, bridge, rtc

    async def test_replays_offer_and_candidates_on_same_guid_then_requires_native_bye(self):
        peer, bridge, rtc = self.setup()
        replay = [json.dumps({"candidate": "candidate:abc", "sdpMid": "0", "sdpMLineIndex": 0}),
                  json.dumps({"type": "offer", "sdp": "original offer"})]
        self.assertTrue(await reaper.recover(bridge, "existing-guid", replay, rtc=rtc))
        self.assertEqual(peer.remote.sdp, "original offer")
        self.assertEqual(peer.candidates[0].raw, "abc")
        self.assertEqual(bridge.sent, [("existing-guid", {"type": "answer", "sdp": "local answer"})])
        self.assertTrue(peer.closed.is_set())
        self.assertTrue(bridge.reader_closed)

    async def test_local_peer_close_without_native_terminal_times_out(self):
        peer, bridge, rtc = self.setup(terminal=False)
        with self.assertRaises(asyncio.TimeoutError):
            await reaper.recover(bridge, "existing-guid", [json.dumps({"type": "offer", "sdp": "offer"})],
                                 timeout=0.03, rtc=rtc)
        self.assertTrue(peer.closed.is_set())
        self.assertTrue(bridge.reader_closed)

    async def test_cancellation_closes_peer_and_reader(self):
        peer, bridge, rtc = self.setup(connect=False)
        task = asyncio.create_task(reaper.recover(bridge, "existing-guid", [], rtc=rtc))
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(peer.closed.is_set())
        self.assertTrue(bridge.reader_closed)

    async def test_reader_failure_is_not_removal(self):
        peer, bridge, rtc = self.setup()
        async def broken(guid):
            raise RuntimeError("private native failure")
            yield
        bridge.messages = broken
        with self.assertRaises(RuntimeError):
            await reaper.recover(bridge, "existing-guid", [], rtc=rtc)
        self.assertTrue(peer.closed.is_set())


class Adapter(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        def request():
            return SimpleNamespace(jsep_msg=SimpleNamespace(id=SimpleNamespace(guid=None), message=None))
        proto = SimpleNamespace(SendJsepMessageRequest=request,
                                ReceiveJsepMessageRequest=lambda **kw: SimpleNamespace(**kw),
                                Id=lambda **kw: SimpleNamespace(**kw))
        modules = {
            "recovery_test.adapters.rtc_reaper": reaper,
            "recovery_test.adapters": SimpleNamespace(rtc_reaper=reaper),
            "recovery_test.proto": SimpleNamespace(ice_config_pb2=SimpleNamespace(), rtc_service_v2_pb2=proto,
                                                  rtc_service_v2_pb2_grpc=SimpleNamespace(RtcStub=lambda channel: channel)),
        }
        self.module_patch = patch.dict(sys.modules, modules)
        self.module_patch.start()
        spec = importlib.util.spec_from_file_location("recovery_test.adapters.videobridge", PATH.with_name("videobridge.py"))
        self.adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.adapter)
        self.stub = SimpleNamespace(SendJsepMessage=AsyncMock(side_effect=RuntimeError("RPC failed")))
        self.bridge = self.adapter.Bridge(self.stub, [])
        self.bridge._participants["own"] = {"messages": [], "bytes": 0, "overflow": False,
                                             "answer_attempted": False, "recovered": False}

    def tearDown(self):
        self.module_patch.stop()

    async def test_answer_rpc_failure_forbids_takeover(self):
        with self.assertRaises(RuntimeError):
            await self.bridge.send("own", json.dumps({"type": "answer", "sdp": "private"}))
        self.assertFalse(await self.bridge.close_unnegotiated("own"))

    async def test_unknown_guid_cannot_allocate(self):
        with self.assertRaises(reaper.RecoveryError):
            await self.bridge.close_unnegotiated("unknown")

    async def test_cache_overflow_forbids_takeover(self):
        self.bridge._participants["own"]["overflow"] = True
        with self.assertRaises(reaper.RecoveryError):
            await self.bridge.close_unnegotiated("own")

    async def test_reader_cache_limit_clears_payload_and_cancels_native_reader(self):
        class Call:
            cancelled = False
            async def __aiter__(self):
                for _ in range(129):
                    yield SimpleNamespace(jsep_msg=SimpleNamespace(message="payload"))
            def cancel(self):
                self.cancelled = True
        call = Call()
        self.stub.ReceiveJsepMessageStream = lambda *args, **kwargs: call
        self.assertEqual(len([item async for item in self.bridge.messages("own")]), 129)
        state = self.bridge._participants["own"]
        self.assertTrue(state["overflow"])
        self.assertEqual(state["messages"], [])
        self.assertTrue(call.cancelled)
        with self.assertRaises(reaper.RecoveryError):
            await self.bridge.close_unnegotiated("own")

    async def test_pre_answer_recovery_failure_remains_retryable(self):
        recover = AsyncMock(side_effect=[reaper.RecoveryError('before answer'), True])
        with patch.object(reaper, 'recover', recover):
            with self.assertRaises(reaper.RecoveryError):
                await self.bridge.close_unnegotiated('own')
            self.assertFalse(self.bridge._participants['own']['recovery_started'])
            self.assertTrue(await self.bridge.close_unnegotiated('own'))
        self.assertEqual(recover.await_count, 2)

    async def test_success_replays_cache_and_is_idempotent(self):
        self.bridge._participants["own"]["messages"] = ["original"]
        with patch.object(reaper, "recover", AsyncMock(return_value=True)) as recover:
            self.assertTrue(await self.bridge.close_unnegotiated("own"))
            self.assertTrue(await self.bridge.close_unnegotiated("own"))
            recover.assert_awaited_once_with(self.bridge, "own", ("original",))
        self.assertEqual(self.bridge._participants["own"]["messages"], [])


if __name__ == "__main__":
    unittest.main()
