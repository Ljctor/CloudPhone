"""Real screenshot function against fake gRPC replies, without generated protos."""
import ast
import asyncio
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

SRC = Path(__file__).resolve().parents[1] / "src/overlay/gateway/src"
sys.path.insert(0, str(SRC))
from videobridge_gateway.plugins import CaptureError, Screenshots


class RpcFailure(Exception):
    def __init__(self, name):
        super().__init__("private endpoint and token")
        self.name = name

    def code(self):
        return SimpleNamespace(name=self.name)


class Transport(unittest.IsolatedAsyncioTestCase):
    def function(self, reply):
        tree = ast.parse((SRC / "videobridge_gateway/gateway_server.py").read_text())
        function = next(node for node in tree.body
                        if isinstance(node, ast.AsyncFunctionDef) and node.name == "read_screenshot")
        class ImageFormat:
            RGB888 = 1
            def __init__(self, **kwargs):
                pass
        async def get_screenshot(*args, **kwargs):
            self.assertEqual(kwargs["timeout"], 3)
            if isinstance(reply, Exception):
                raise reply
            return reply
        namespace = {
            "EMULATOR_CHANNEL": object(), "CaptureError": CaptureError,
            "grpc": SimpleNamespace(RpcError=RpcFailure),
            "ec": SimpleNamespace(ImageFormat=ImageFormat),
            "ec_grpc": SimpleNamespace(EmulatorControllerStub=lambda channel:
                                      SimpleNamespace(getScreenshot=get_screenshot)),
            "get_emulator_metadata": lambda: (),
        }
        exec(compile(ast.Module(body=[function], type_ignores=[]), "screenshot", "exec"), namespace)
        return namespace["read_screenshot"]

    async def test_transport_status_survives_shared_capture_without_details(self):
        for status, expected in (("DEADLINE_EXCEEDED", "deadline_exceeded"),
                                 ("UNAVAILABLE", "unavailable"),
                                 ("RESOURCE_EXHAUSTED", "resource_exhausted"),
                                 ("PRIVATE_UNRECOGNIZED", "unknown")):
            with self.subTest(status=status):
                capture = Screenshots(self.function(RpcFailure(status)))
                self.assertIsNone(await capture.get("verify"))
                await asyncio.sleep(0)
                stats = capture.stats()
                self.assertEqual(stats["last_error"], expected)
                self.assertEqual(stats["timeouts"], int(expected == "deadline_exceeded"))
                self.assertNotIn("private", repr(stats))
                self.assertEqual(str(CaptureError(expected)), expected)

    async def test_invalid_frame_and_valid_frame(self):
        invalid = SimpleNamespace(format=SimpleNamespace(width=2, height=2), image=b"rgb")
        capture = Screenshots(self.function(invalid))
        self.assertIsNone(await capture.get("verify"))
        self.assertEqual(capture.stats()["last_error"], "invalid_frame")
        valid = SimpleNamespace(format=SimpleNamespace(width=1, height=1), image=b"rgb")
        capture = Screenshots(self.function(valid))
        self.assertEqual(await capture.get("verify"), (1, 1, b"rgb"))
        self.assertEqual(capture.stats()["succeeded"], 1)
