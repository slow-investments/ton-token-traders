"""Conversion between raw (``0:ABC…``) and user-friendly (``EQ…``/``UQ…``) TON addresses."""

import base64

_TAG_BOUNCEABLE = 0x11
_TAG_NON_BOUNCEABLE = 0x51
_TAG_TESTNET = 0x80


def _crc16(data: bytes) -> int:
    """CRC-16/XMODEM, the checksum used by user-friendly TON addresses."""
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


def to_raw(address: str) -> str:
    """Normalize any address form to raw ``workchain:HEX`` with upper-case hex."""
    address = address.strip()
    if ":" in address:
        workchain, _, hex_part = address.partition(":")
        try:
            hash_part = bytes.fromhex(hex_part)
            workchain_id = int(workchain)
        except ValueError:
            raise ValueError(f"invalid raw address {address!r}") from None
        if len(hash_part) != 32:
            raise ValueError(f"invalid raw address {address!r}: hash must be 32 bytes")
        return f"{workchain_id}:{hash_part.hex().upper()}"

    try:
        data = base64.urlsafe_b64decode(address.replace("+", "-").replace("/", "_"))
    except ValueError:
        raise ValueError(f"invalid address {address!r}") from None
    if len(data) != 36:
        raise ValueError(f"invalid address {address!r}: expected 48 base64 characters")
    if _crc16(data[:34]) != int.from_bytes(data[34:], "big"):
        raise ValueError(f"invalid address {address!r}: checksum mismatch")
    if data[0] & ~_TAG_TESTNET not in (_TAG_BOUNCEABLE, _TAG_NON_BOUNCEABLE):
        raise ValueError(f"invalid address {address!r}: unknown tag")
    workchain_id = int.from_bytes(data[1:2], "big", signed=True)
    return f"{workchain_id}:{data[2:34].hex().upper()}"


def to_friendly(address: str, *, bounceable: bool = True) -> str:
    """Convert any address form to the user-friendly base64url form (mainnet)."""
    workchain, _, hex_part = to_raw(address).partition(":")
    tag = _TAG_BOUNCEABLE if bounceable else _TAG_NON_BOUNCEABLE
    body = bytes([tag]) + int(workchain).to_bytes(1, "big", signed=True) + bytes.fromhex(hex_part)
    return base64.urlsafe_b64encode(body + _crc16(body).to_bytes(2, "big")).decode()
