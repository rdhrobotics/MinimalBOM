"""KiCad pcbnew ActionPlugin entry point for RDH Robotics MinimalBOM."""

from __future__ import annotations

import os
from typing import Optional

import pcbnew
import wx

from .ui.dialog import BomExtractorDialog


class BomExtractorPlugin(pcbnew.ActionPlugin):
    """Export KiCad BOM to formatted MS Excel (.xlsx) with minimal Package Size."""

    _dialog: Optional[BomExtractorDialog] = None

    def defaults(self) -> None:
        self.name = "MinimalBOM (RDH Robotics)"
        self.category = "Manufacturing"
        self.description = (
            "RDH Robotics MinimalBOM — Export BOM in MS Excel (.xlsx) format with Package and minimal Package Size."
        )
        self.show_toolbar_button = True
        icon_path = os.path.join(os.path.dirname(__file__), "icon.png")
        self.icon_file_name = icon_path
        self.dark_icon_file_name = icon_path

    @staticmethod
    def _clear_dialog() -> None:
        BomExtractorPlugin._dialog = None

    def Run(self) -> None:
        if BomExtractorPlugin._dialog is not None:
            try:
                BomExtractorPlugin._dialog.Raise()
                return
            except RuntimeError:
                BomExtractorPlugin._dialog = None

        board = pcbnew.GetBoard()
        if board is None:
            wx.MessageBox(
                "No PCB board is currently open.",
                "MinimalBOM — RDH Robotics",
                wx.OK | wx.ICON_WARNING,
            )
            return

        parent = wx.FindWindowByName("PcbFrame") or wx.GetActiveWindow()
        dlg = BomExtractorDialog(
            parent,
            board,
            pcbnew_mod=pcbnew,
            on_close=self._clear_dialog,
        )
        BomExtractorPlugin._dialog = dlg
        dlg.Show()
