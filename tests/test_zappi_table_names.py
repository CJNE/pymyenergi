"""The Zappi tables are named after the API field that is their key"""

from pymyenergi import zappi


def test_names_from_earlier_releases_still_work():
    """Code that imports an old name gets the same table."""
    assert zappi.STATES is zappi.STA_STATUS
    assert zappi.APP_STATES is zappi.ZSH_STATUS
    assert zappi.APP_STATES_BY_STA is zappi.STA_APP_STATUS
    assert zappi.SMARTREGS_CHARGE_DELAY_STATES is zappi.ZSH_CHARGE_DELAY
