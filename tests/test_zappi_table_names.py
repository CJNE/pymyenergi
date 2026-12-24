"""The Zappi tables are named after the API field that is their key"""

from pymyenergi import zappi


def test_tables_are_named_after_their_key():
    """`sta` tables start with STA_, `zsh` tables with ZSH_."""
    assert zappi.STA_STATUS[3] == "Charging"
    assert zappi.STA_APP_STATUS[3] == "charging..."
    assert zappi.ZSH_STATUS[12] == "charging..."
    assert zappi.ZSH_CHARGE_DELAY[54] == "Charge Start Delay"


def test_names_from_earlier_releases_still_work():
    """Code that imports an old name gets the same table."""
    assert zappi.STATES is zappi.STA_STATUS
    assert zappi.APP_STATES is zappi.ZSH_STATUS
    assert zappi.APP_STATES_BY_STA is zappi.STA_APP_STATUS
    assert zappi.SMARTREGS_CHARGE_DELAY_STATES is zappi.ZSH_CHARGE_DELAY
