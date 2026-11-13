"""Release an unanswered native RTC participant using a short local connection.

The emulator ignores incoming bye. Completing negotiation lets its normal ICE
failure callback remove the participant after our local peer closes. No new
participant is allocated here. Signaling and identifiers stay in memory.
"""
import asyncio
from contextlib import aclosing
import json
import weakref

RECOVERY_TIMEOUT = 30
_slots = weakref.WeakKeyDictionary()


def slots():
    """Limit temporary local peers; semaphore ownership stays in this loop."""
    loop = asyncio.get_running_loop()
    if loop not in _slots:
        _slots[loop] = asyncio.Semaphore(2)
    return _slots[loop]


async def wait_terminal(bridge, guid, timeout=5):
    """Retry an ambiguous cleanup by observing, never by renegotiating again."""
    async def read():
        async with aclosing(bridge.messages(guid)) as messages:
            async for raw in messages:
                if raw and json.loads(raw).get('bye') == 'disconnected':
                    return True
        raise RecoveryError('Native participant removal unconfirmed')
    return await asyncio.wait_for(read(), timeout)


class RecoveryError(RuntimeError):
    """Native participant removal was not confirmed."""


async def recover(bridge, guid, replay, *, timeout=RECOVERY_TIMEOUT, rtc=None):
    """Return only after native terminal signaling; raise on incomplete cleanup.

    rtc is an optional (peer, description, candidate-parser) tuple for tests.
    Call only after the original signaling reader has finished closing.
    """
    if rtc is None:
        from aiortc import RTCConfiguration, RTCPeerConnection, RTCSessionDescription
        from aiortc.sdp import candidate_from_sdp
        peer = RTCPeerConnection(RTCConfiguration(iceServers=[]))
        description = RTCSessionDescription
        parse_candidate = candidate_from_sdp
    else:
        peer, description, parse_candidate = rtc
    connected = asyncio.Event()
    removed = asyncio.Event()
    failed = asyncio.Event()
    remote_ready = False
    answer_sent = False
    locally_closed = False
    pending = []
    reader = None

    @peer.on("connectionstatechange")
    async def changed():
        if peer.connectionState == "connected":
            connected.set()
        elif peer.connectionState == "failed":
            failed.set()

    async def candidate(message):
        if isinstance(message.get("candidate"), dict):
            message = message["candidate"]
        raw = message.get("candidate")
        if not raw:
            return
        value = parse_candidate(raw.removeprefix("candidate:"))
        value.sdpMid = message.get("sdpMid")
        value.sdpMLineIndex = message.get("sdpMLineIndex")
        await peer.addIceCandidate(value)

    async def process(raw):
        nonlocal remote_ready, answer_sent
        message = json.loads(raw)
        if not isinstance(message, dict):
            raise RecoveryError("Invalid recovery signaling")
        if message.get("bye") == "disconnected":
            removed.set()
        elif "sdp" in message:
            desc = message["sdp"] if isinstance(message["sdp"], dict) else message
            if desc.get("type") != "offer" or answer_sent:
                return
            await peer.setRemoteDescription(description(sdp=desc["sdp"], type="offer"))
            remote_ready = True
            for item in pending:
                await candidate(item)
            pending.clear()
            await peer.setLocalDescription(await peer.createAnswer())
            # This call marks the answer attempted before its RPC starts.
            answer_sent = True
            await bridge.send(guid, json.dumps({"type": "answer", "sdp": peer.localDescription.sdp}))
        elif "candidate" in message:
            if remote_ready:
                await candidate(message)
            else:
                if len(pending) >= 128:
                    raise RecoveryError("Too many recovery candidates")
                pending.append(message)

    async def receive():
        for raw in replay:
            await process(raw)
            if removed.is_set():
                return
        async with aclosing(bridge.messages(guid)) as messages:
            async for raw in messages:
                if not raw:
                    raise RecoveryError("Empty recovery signaling")
                await process(raw)
                if removed.is_set():
                    return
        # A clean terminal stream after closing the negotiated peer is also
        # accepted; errors/cancellation never pass through this branch.
        if locally_closed and connected.is_set():
            removed.set()
        else:
            raise RecoveryError("Recovery signaling ended before closure")

    try:
        async def operation():
            nonlocal reader, locally_closed
            reader = asyncio.create_task(receive())
            waits = [asyncio.create_task(event.wait()) for event in (connected, removed, failed)]
            try:
                await asyncio.wait([reader, *waits], return_when=asyncio.FIRST_COMPLETED)
                if reader.done():
                    await reader
                if removed.is_set():
                    return True
                if not connected.is_set():
                    raise RecoveryError("Recovery peer failed to connect")
                locally_closed = True
                await peer.close()
                # Continue consuming signaling until the native owner vanishes.
                await reader
                if not removed.is_set():
                    raise RecoveryError("Native participant removal unconfirmed")
                return True
            finally:
                for task in waits:
                    task.cancel()
                await asyncio.gather(*waits, return_exceptions=True)
        return await asyncio.wait_for(operation(), timeout)
    finally:
        if reader is not None:
            reader.cancel()
            await asyncio.gather(reader, return_exceptions=True)
        await peer.close()
