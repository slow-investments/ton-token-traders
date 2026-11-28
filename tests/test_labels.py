from ton_token_traders.labels import CONTRACT, DEX, UNKNOWN, WALLET, address_kind, dex_names, display_name, friendly, short
from ton_token_traders.ledger import AddressInfo

ADDRESS = "0:0CD8A583A7D94DD18BF1BDF49B234AF28C15F033BD2B6A4A4D2076EE1136AD45"

WALLET_INFO = AddressInfo(None, ("wallet_v4r2",))
NAMED_WALLET = AddressInfo("fond.ton", ("wallet_v5r1",))
VAULT = AddressInfo(None, ("dedust_vault",))
SHARED_VAULT = AddressInfo(None, ("coffee_vault", "dedust_vault"))
ROUTER = AddressInfo(None, ("stonfi_router",))
OTHER = AddressInfo(None, ("daolama_vault",))


def test_address_kind():
    assert address_kind(WALLET_INFO) == WALLET
    assert address_kind(VAULT) == DEX
    assert address_kind(ROUTER) == DEX
    assert address_kind(OTHER) == CONTRACT
    assert address_kind(AddressInfo()) == UNKNOWN
    assert address_kind(None) == UNKNOWN


def test_dex_names():
    assert dex_names(VAULT) == ["DeDust"]
    assert dex_names(SHARED_VAULT) == ["swap.coffee", "DeDust"]
    assert dex_names(WALLET_INFO) == []
    assert dex_names(None) == []


def test_friendly_form_depends_on_the_kind():
    assert friendly(ADDRESS, WALLET_INFO).startswith("UQ")
    assert friendly(ADDRESS, None).startswith("UQ")
    assert friendly(ADDRESS, VAULT).startswith("EQ")
    assert friendly(ADDRESS, OTHER).startswith("EQ")


def test_short_keeps_both_ends():
    assert short(ADDRESS, VAULT) == "EQAM…RWA1"


def test_display_name():
    assert display_name(ADDRESS, NAMED_WALLET) == "fond.ton"
    assert display_name(ADDRESS, WALLET_INFO) == short(ADDRESS, WALLET_INFO)
    assert display_name(ADDRESS, None) == short(ADDRESS, None)
    assert display_name(ADDRESS, VAULT) == "DeDust · EQAM…RWA1"
    assert display_name(ADDRESS, SHARED_VAULT) == "swap.coffee / DeDust · EQAM…RWA1"
    assert display_name(ADDRESS, OTHER) == "daolama vault · EQAM…RWA1"
