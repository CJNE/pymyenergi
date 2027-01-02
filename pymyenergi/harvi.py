from . import HARVI
from .base_device import BaseDevice


class Harvi(BaseDevice):
    """A Harvi, a wireless sender for three CT clamps."""

    @property
    def kind(self) -> str:
        return HARVI

    @property
    def prefix(self) -> str:
        return "H"

    def show(self, short_format: bool = False) -> str:
        """Returns a string with all data in human readable format"""
        ret = self._show_name()
        if short_format:
            return ret
        ret = ret.center(80, "-") + "\n"
        return ret + self._show_clamps()
