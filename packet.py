"""Packet format: one JSON object per UDP datagram, at most 1,200 bytes.
Fields: src, dst, hop (hop limit), type, id (message ID), run, payload."""
import json

MAX_BYTES = 1200
TYPES = ("PROBE", "ECHO", "DATA", "ACK")
FIELDS = ("src", "dst", "hop", "type", "id", "run", "payload")


class BadPacket(Exception):
    pass


def make(src, dst, ptype, msg_id, payload="", run="r0", hop=8):
    return {"src": src, "dst": dst, "hop": hop, "type": ptype,
            "id": msg_id, "run": run, "payload": payload}


def encode(pkt):
    data = json.dumps(pkt).encode()
    if len(data) > MAX_BYTES:
        raise BadPacket(f"packet is {len(data)} bytes, limit is {MAX_BYTES}")
    return data


def decode(data):
    if len(data) > MAX_BYTES:
        raise BadPacket("oversized")
    try:
        pkt = json.loads(data)
    except ValueError:
        raise BadPacket("not valid JSON")
    if not isinstance(pkt, dict) or any(f not in pkt for f in FIELDS):
        raise BadPacket("missing fields")
    if pkt["type"] not in TYPES or not isinstance(pkt["hop"], int):
        raise BadPacket("bad type or hop limit")
    return pkt
