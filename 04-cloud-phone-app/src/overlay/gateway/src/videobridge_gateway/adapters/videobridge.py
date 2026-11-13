"""The emulator's Video Bridge (gRPC Rtc service): one WebRTC stream per
signalling session, JSEP messages both ways as text."""

import json

from . import rtc_reaper
from ..proto import ice_config_pb2 as ice
from ..proto import rtc_service_v2_pb2 as rtc
from ..proto import rtc_service_v2_pb2_grpc as rtc_grpc


class Bridge:
    def __init__(self, channel, metadata):
        self.stub = rtc_grpc.RtcStub(channel)
        self.metadata = metadata
        self._participants = {}

    async def open(self, stun):
        """A new stream with this ICE server; its id (guid)."""
        ice_config = ice.IceServerConfig()
        stun_server = ice_config.ice_servers.add()
        stun_server.urls.append(stun)
        response = await self.stub.RequestRtcStream(rtc.RtcStreamRequest(ice_server_config=ice_config),
                                                    metadata=self.metadata, timeout=10)
        guid = response.id.guid
        self._participants[guid] = {"messages": [], "bytes": 0, "overflow": False,
                                    "answer_attempted": False, "recovered": False}
        return guid

    async def messages(self, guid):
        """The stream's JSEP messages from the emulator, as texts."""
        request = rtc.ReceiveJsepMessageRequest(id=rtc.Id(guid=guid))
        call = self.stub.ReceiveJsepMessageStream(request, metadata=self.metadata)
        try:
            async for response in call:
                text = response.jsep_msg.message
                state = self._participants.get(guid)
                if state is not None and not state["answer_attempted"] and not state["overflow"]:
                    size = len(text.encode("utf-8"))
                    if len(state["messages"]) >= 128 or state["bytes"] + size > 1024 * 1024:
                        state["overflow"] = True
                        state["messages"].clear()
                    else:
                        state["messages"].append(text)
                        state["bytes"] += size
                yield text
        finally:
            # Closing the Python generator must also release the gRPC reader.
            call.cancel()

    async def send(self, guid, text):
        """One JSEP message to the emulator."""
        state = self._participants.get(guid)
        try:
            message = json.loads(text)
            if isinstance(message, dict) and "sdp" in message:
                # Fail closed before the RPC: a lost response is ambiguous.
                if state is not None:
                    state["answer_attempted"] = True
        except (ValueError, TypeError):
            pass
        request = rtc.SendJsepMessageRequest()
        request.jsep_msg.id.guid = guid
        request.jsep_msg.message = text
        await self.stub.SendJsepMessage(request, metadata=self.metadata, timeout=5)

    async def close_unnegotiated(self, guid):
        """Recover only our own unanswered GUID, after its reader is closed.

        False means takeover is ineligible, never confirmed removal. Exceptions
        retain caller cleanup ownership; True means terminal native signaling.
        """
        state = self._participants.get(guid)
        if state is None:
            raise rtc_reaper.RecoveryError("Unknown recovery participant")
        if state["recovered"]:
            return True
        if state.get("recovery_started"):
            result = await rtc_reaper.wait_terminal(self, guid)
            state["recovered"] = bool(result)
            return result
        if state["answer_attempted"]:
            return False
        if state["overflow"]:
            raise rtc_reaper.RecoveryError("Recovery signaling cache exceeded")
        async with rtc_reaper.slots():
            # Another owner may have completed while this caller queued.
            if state["recovered"]:
                return True
            if state.get("recovery_started"):
                return await rtc_reaper.wait_terminal(self, guid)
            if state["answer_attempted"]:
                return False
            state["recovery_started"] = True
            try:
                result = await rtc_reaper.recover(self, guid, tuple(state["messages"]))
            except BaseException:
                # Import/offer/candidate failures before an answer are safe
                # to retry. Once an SDP RPC was attempted, only observe.
                if not state["answer_attempted"]:
                    state["recovery_started"] = False
                raise
        if result:
            state["recovered"] = True
            state["messages"].clear()
        return result
