"""What an address is (wallet, DEX contract, other contract) and how to show it."""

from .addresses import to_friendly
from .ledger import AddressInfo

WALLET = "wallet"
DEX = "dex"
CONTRACT = "contract"
UNKNOWN = "unknown"  # nothing recognised: usually a wallet that was never deployed

# Substring of an indexer interface name -> the DEX it belongs to.
_DEX_NAMES = {"dedust": "DeDust", "stonfi": "STON.fi", "coffee": "swap.coffee", "tonco": "TONCO"}


def dex_names(info: AddressInfo | None) -> list[str]:
    """DEXes whose contract (vault, router, pool) this address is."""
    names = []
    for interface in info.interfaces if info else ():
        for marker, name in _DEX_NAMES.items():
            if marker in interface and name not in names:
                names.append(name)
    return names


def address_kind(info: AddressInfo | None) -> str:
    if not info or not info.interfaces:
        return UNKNOWN
    if dex_names(info):
        return DEX
    if any(interface.startswith("wallet") for interface in info.interfaces):
        return WALLET
    return CONTRACT


def friendly(address: str, info: AddressInfo | None = None) -> str:
    """User-friendly address: ``UQ…`` for wallets, ``EQ…`` for contracts, as explorers show them."""
    return to_friendly(address, bounceable=address_kind(info) in (DEX, CONTRACT))


def short(address: str, info: AddressInfo | None = None) -> str:
    text = friendly(address, info)
    return f"{text[:4]}…{text[-4:]}"


def display_name(address: str, info: AddressInfo | None = None) -> str:
    """Short human label: DNS name, DEX name or contract type, falling back to the address."""
    kind = address_kind(info)
    if kind == DEX:
        return f"{' / '.join(dex_names(info))} · {short(address, info)}"
    if info and info.domain:
        return info.domain
    if kind == CONTRACT:
        return f"{info.interfaces[0].replace('_', ' ')} · {short(address, info)}"
    return short(address, info)
