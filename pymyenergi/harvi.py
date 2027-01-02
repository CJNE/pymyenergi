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
        ret = ""
        name = ""
        if self.name:
            name = f" {self.name}"
        ret = ret + f"Harvi S/N {self.serial_number}"
        ret = ret + f"{name}"
        if short_format:
            return ret
        ret = ret.center(80, "-") + "\n"
        return ret + self._show_clamps()
