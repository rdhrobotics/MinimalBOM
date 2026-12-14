"""wxPython BOM preview & Excel export dialog for KiCad."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
from typing import Callable, List, Optional

import wx
import wx.adv
import wx.grid

from ..core.bom_model import BomComponent, BomOptions, BomRow, build_bom_rows
from ..core.config import PluginConfig, load_config, save_config
from ..core.pcb_reader import ProjectMetadata, extract_from_board, find_sibling_schematic
from ..core.sch_reader import extract_from_schematic, read_schematic_title_block
from ..core.xlsx_writer import write_bom_xlsx

_SORT_CHOICES = [
    ("Package -> Reference (Recommended)", "package_ref"),
    ("Reference (A-Z)", "ref"),
    ("Value", "value"),
    ("Quantity (High -> Low)", "qty_desc"),
]

_THT_CHOICES = ["Through Hole", "Throw Hole", "THT"]


def _open_file_native(path: str) -> None:
    """Open exported workbook with the OS default spreadsheet application."""
    if os.name == "nt":
        os.startfile(path)  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", path])
    else:
        subprocess.Popen(["xdg-open", path])


class BomExtractorDialog(wx.Dialog):
    """Interactive BOM preview & MS Excel export dialog."""

    def __init__(
        self,
        parent: Optional[wx.Window],
        board,
        pcbnew_mod=None,
        on_close: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(
            parent,
            title="MinimalBOM — RDH Robotics (MS Excel Export)",
            style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER | wx.MAXIMIZE_BOX,
        )
        self._board = board
        self._pcbnew = pcbnew_mod
        self._on_close = on_close
        self._config: PluginConfig = load_config()

        self._pcb_components: List[BomComponent] = []
        self._pcb_meta = ProjectMetadata()
        self._rows: List[BomRow] = []
        self._user_edited_title = False
        self._user_edited_subtitle = False
        self._user_edited_output = False

        self._load_pcb_data()
        self._build_ui()
        self._populate_initial_fields()
        self._recompute_bom()

        self.SetMinSize(wx.Size(860, 580))
        self.SetSize(wx.Size(960, 660))
        self.CentreOnParent()

        self.Bind(wx.EVT_CLOSE, self._handle_close)

    def _load_pcb_data(self) -> None:
        if self._board is None:
            return
        self._pcb_components, self._pcb_meta = extract_from_board(
            self._board, pcbnew_mod=self._pcbnew
        )

    def _build_ui(self) -> None:
        root = wx.BoxSizer(wx.VERTICAL)

        # --- Section 1: Source & Excel Header Block ---
        src_box = wx.StaticBoxSizer(wx.VERTICAL, self, "Source && Excel Header")
        src_parent = src_box.GetStaticBox()

        src_row = wx.BoxSizer(wx.HORIZONTAL)
        src_row.Add(wx.StaticText(src_parent, label="Source:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.rb_pcb = wx.RadioButton(src_parent, label="Active PCB Board", style=wx.RB_GROUP)
        self.rb_sch = wx.RadioButton(src_parent, label="Schematic (.kicad_sch)")
        self.rb_pcb.SetValue(True)
        src_row.Add(self.rb_pcb, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 12)
        src_row.Add(self.rb_sch, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)

        self.txt_sch_path = wx.TextCtrl(src_parent)
        self.btn_browse_sch = wx.Button(src_parent, label="Browse...")
        src_row.Add(self.txt_sch_path, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        src_row.Add(self.btn_browse_sch, 0, wx.ALIGN_CENTER_VERTICAL)
        src_box.Add(src_row, 0, wx.EXPAND | wx.ALL, 6)

        hdr_grid = wx.FlexGridSizer(cols=4, vgap=6, hgap=10)
        hdr_grid.AddGrowableCol(1, 1)
        hdr_grid.AddGrowableCol(3, 1)

        hdr_grid.Add(wx.StaticText(src_parent, label="Title (Row 1):"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.txt_title = wx.TextCtrl(src_parent)
        hdr_grid.Add(self.txt_title, 1, wx.EXPAND)

        hdr_grid.Add(wx.StaticText(src_parent, label="Subtitle (Row 2):"), 0, wx.ALIGN_CENTER_VERTICAL)
        self.txt_subtitle = wx.TextCtrl(src_parent)
        hdr_grid.Add(self.txt_subtitle, 1, wx.EXPAND)

        src_box.Add(hdr_grid, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        root.Add(src_box, 0, wx.EXPAND | wx.ALL, 8)

        # --- Section 2: Filtering, Package Naming & Sort Options ---
        opt_box = wx.StaticBoxSizer(wx.VERTICAL, self, "Extraction Options")
        opt_parent = opt_box.GetStaticBox()

        chk_row = wx.BoxSizer(wx.HORIZONTAL)
        self.chk_excl_bom = wx.CheckBox(opt_parent, label='Skip "Exclude from BOM"')
        self.chk_excl_dnp = wx.CheckBox(opt_parent, label="Skip DNP")
        self.chk_excl_mech = wx.CheckBox(opt_parent, label="Skip TestPoints / Mounting Holes")
        self.chk_ic_sep = wx.CheckBox(opt_parent, label='Classify ICs as "IC"')

        self.chk_excl_bom.SetValue(self._config.exclude_from_bom)
        self.chk_excl_dnp.SetValue(self._config.exclude_dnp)
        self.chk_excl_mech.SetValue(self._config.exclude_mechanical)
        self.chk_ic_sep.SetValue(self._config.ic_as_separate)

        chk_row.Add(self.chk_excl_bom, 0, wx.RIGHT, 14)
        chk_row.Add(self.chk_excl_dnp, 0, wx.RIGHT, 14)
        chk_row.Add(self.chk_excl_mech, 0, wx.RIGHT, 14)
        chk_row.Add(self.chk_ic_sep, 0)
        opt_box.Add(chk_row, 0, wx.EXPAND | wx.ALL, 6)

        fmt_row = wx.BoxSizer(wx.HORIZONTAL)
        fmt_row.Add(wx.StaticText(opt_parent, label="THT Label:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.cmb_tht = wx.Choice(opt_parent, choices=_THT_CHOICES)
        tht_idx = _THT_CHOICES.index(self._config.tht_label) if self._config.tht_label in _THT_CHOICES else 0
        self.cmb_tht.SetSelection(tht_idx)
        fmt_row.Add(self.cmb_tht, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)

        fmt_row.Add(wx.StaticText(opt_parent, label="Sort Order:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        self.cmb_sort = wx.Choice(opt_parent, choices=[label for label, _ in _SORT_CHOICES])
        sort_idx = next(
            (i for i, (_, key) in enumerate(_SORT_CHOICES) if key == self._config.sort_mode),
            0,
        )
        self.cmb_sort.SetSelection(sort_idx)
        fmt_row.Add(self.cmb_sort, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 18)

        self.chk_remember_edits = wx.CheckBox(opt_parent, label="Remember Package Size edits")
        self.chk_remember_edits.SetValue(True)
        fmt_row.Add(self.chk_remember_edits, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 10)

        self.btn_clear_overrides = wx.Button(opt_parent, label="Clear Saved Sizes")
        fmt_row.Add(self.btn_clear_overrides, 0, wx.ALIGN_CENTER_VERTICAL)

        opt_box.Add(fmt_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 6)
        root.Add(opt_box, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # --- Section 3: Editable Live Preview Grid ---
        prev_box = wx.StaticBoxSizer(wx.VERTICAL, self, "BOM Preview (Double-click cells to adjust before export)")
        prev_parent = prev_box.GetStaticBox()

        self.lbl_summary = wx.StaticText(prev_parent, label="")
        prev_box.Add(self.lbl_summary, 0, wx.LEFT | wx.RIGHT | wx.TOP, 4)

        self.grid = wx.grid.Grid(prev_parent)
        self.grid.CreateGrid(0, 6)
        self.grid.SetRowLabelSize(38)
        col_defs = [
            ("Value", 160),
            ("Package", 110),
            ("Package Size", 125),
            ("BOM", 280),
            ("QUT.", 60),
            ("KiCad Footprint (Ref Only)", 200),
        ]
        for idx, (name, width) in enumerate(col_defs):
            self.grid.SetColLabelValue(idx, name)
            self.grid.SetColSize(idx, width)
        self.grid.EnableDragRowSize(True)
        prev_box.Add(self.grid, 1, wx.EXPAND | wx.ALL, 4)
        root.Add(prev_box, 1, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        # --- Section 4: Output File & Action Buttons ---
        out_row = wx.BoxSizer(wx.HORIZONTAL)
        out_row.Add(wx.StaticText(self, label="Excel Output:"), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 8)
        self.txt_output = wx.TextCtrl(self)
        self.btn_browse_out = wx.Button(self, label="Browse...")
        out_row.Add(self.txt_output, 1, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 6)
        out_row.Add(self.btn_browse_out, 0, wx.ALIGN_CENTER_VERTICAL)
        root.Add(out_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 8)

        btn_row = wx.BoxSizer(wx.HORIZONTAL)
        self.chk_open_after = wx.CheckBox(self, label="Open Excel file after export")
        self.chk_open_after.SetValue(self._config.open_after_export)
        btn_row.Add(self.chk_open_after, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, 14)

        brand_link = wx.adv.HyperlinkCtrl(
            self,
            label="RDH Robotics (rdhrobotics.in)",
            url="https://rdhrobotics.in",
        )
        btn_row.Add(brand_link, 0, wx.ALIGN_CENTER_VERTICAL)
        btn_row.AddStretchSpacer(1)

        self.btn_refresh = wx.Button(self, label="Refresh")
        self.btn_cancel = wx.Button(self, wx.ID_CANCEL, label="Close")
        self.btn_export = wx.Button(self, wx.ID_OK, label="Export Excel (.xlsx)")
        self.btn_export.SetDefault()

        btn_row.Add(self.btn_refresh, 0, wx.RIGHT, 8)
        btn_row.Add(self.btn_cancel, 0, wx.RIGHT, 8)
        btn_row.Add(self.btn_export, 0)
        root.Add(btn_row, 0, wx.EXPAND | wx.LEFT | wx.RIGHT | wx.BOTTOM, 10)

        self.SetSizer(root)

        # --- Event Bindings ---
        self.rb_pcb.Bind(wx.EVT_RADIOBUTTON, self._on_source_changed)
        self.rb_sch.Bind(wx.EVT_RADIOBUTTON, self._on_source_changed)
        self.btn_browse_sch.Bind(wx.EVT_BUTTON, self._on_browse_sch)
        self.btn_browse_out.Bind(wx.EVT_BUTTON, self._on_browse_out)
        self.btn_refresh.Bind(wx.EVT_BUTTON, lambda _e: self._recompute_bom())
        self.btn_clear_overrides.Bind(wx.EVT_BUTTON, self._on_clear_overrides)
        self.btn_cancel.Bind(wx.EVT_BUTTON, lambda _e: self.Close())
        self.btn_export.Bind(wx.EVT_BUTTON, self._on_export)

        for ctrl in (self.chk_excl_bom, self.chk_excl_dnp, self.chk_excl_mech, self.chk_ic_sep):
            ctrl.Bind(wx.EVT_CHECKBOX, lambda _e: self._recompute_bom())
        self.cmb_tht.Bind(wx.EVT_CHOICE, lambda _e: self._recompute_bom())
        self.cmb_sort.Bind(wx.EVT_CHOICE, lambda _e: self._recompute_bom())

        self.txt_title.Bind(wx.EVT_TEXT, self._on_title_typed)
        self.txt_subtitle.Bind(wx.EVT_TEXT, self._on_subtitle_typed)
        self.txt_output.Bind(wx.EVT_TEXT, self._on_output_typed)
        self.grid.Bind(wx.grid.EVT_GRID_CELL_CHANGED, self._on_grid_cell_changed)

    def _populate_initial_fields(self) -> None:
        sch_path = find_sibling_schematic(self._pcb_meta.source_path)
        if sch_path:
            self.txt_sch_path.SetValue(str(sch_path))
        self._update_sch_controls_state()

        self._set_text_programmatic(self.txt_title, self._pcb_meta.title or "PCB_BOM", "_user_edited_title")
        self._set_text_programmatic(self.txt_subtitle, self._pcb_meta.subtitle, "_user_edited_subtitle")
        self._set_default_output_path()

    def _set_text_programmatic(self, ctrl: wx.TextCtrl, value: str, flag_attr: str) -> None:
        ctrl.ChangeValue(value)
        setattr(self, flag_attr, False)

    def _set_default_output_path(self) -> None:
        if self._user_edited_output:
            return
        src = self._pcb_meta.source_path or self.txt_sch_path.GetValue().strip()
        if src:
            p = Path(src)
            out = p.with_name(f"{p.stem}_BOM.xlsx")
        else:
            out = Path.home() / "BOM_Export.xlsx"
        self.txt_output.ChangeValue(str(out))

    def _update_sch_controls_state(self) -> None:
        use_sch = self.rb_sch.GetValue()
        self.txt_sch_path.Enable(use_sch)
        self.btn_browse_sch.Enable(use_sch)

    def _on_title_typed(self, _evt: wx.CommandEvent) -> None:
        self._user_edited_title = True

    def _on_subtitle_typed(self, _evt: wx.CommandEvent) -> None:
        self._user_edited_subtitle = True

    def _on_output_typed(self, _evt: wx.CommandEvent) -> None:
        self._user_edited_output = True

    def _on_source_changed(self, _evt: wx.CommandEvent) -> None:
        self._update_sch_controls_state()
        self._recompute_bom()

    def _on_browse_sch(self, _evt: wx.CommandEvent) -> None:
        start_dir = ""
        cur = self.txt_sch_path.GetValue().strip() or self._pcb_meta.source_path
        if cur:
            start_dir = str(Path(cur).parent)
        with wx.FileDialog(
            self,
            "Select KiCad Schematic",
            defaultDir=start_dir,
            wildcard="KiCad Schematic (*.kicad_sch)|*.kicad_sch",
            style=wx.FD_OPEN | wx.FD_FILE_MUST_EXIST,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                self.txt_sch_path.SetValue(dlg.GetPath())
                self.rb_sch.SetValue(True)
                self._update_sch_controls_state()
                self._recompute_bom()

    def _on_browse_out(self, _evt: wx.CommandEvent) -> None:
        cur = self.txt_output.GetValue().strip()
        default_dir = str(Path(cur).parent) if cur else ""
        default_file = Path(cur).name if cur else "BOM.xlsx"
        with wx.FileDialog(
            self,
            "Save Excel BOM As",
            defaultDir=default_dir,
            defaultFile=default_file,
            wildcard="MS Excel Workbook (*.xlsx)|*.xlsx",
            style=wx.FD_SAVE | wx.FD_OVERWRITE_PROMPT,
        ) as dlg:
            if dlg.ShowModal() == wx.ID_OK:
                path = dlg.GetPath()
                if not path.lower().endswith(".xlsx"):
                    path += ".xlsx"
                self.txt_output.ChangeValue(path)
                self._user_edited_output = True

    def _current_options(self) -> BomOptions:
        tht_idx = self.cmb_tht.GetSelection()
        tht_label = _THT_CHOICES[tht_idx] if tht_idx != wx.NOT_FOUND else "Through Hole"

        sort_idx = self.cmb_sort.GetSelection()
        sort_mode = _SORT_CHOICES[sort_idx][1] if sort_idx != wx.NOT_FOUND else "package_ref"

        return BomOptions(
            exclude_from_bom=self.chk_excl_bom.GetValue(),
            exclude_dnp=self.chk_excl_dnp.GetValue(),
            exclude_mechanical=self.chk_excl_mech.GetValue(),
            tht_label=tht_label,
            ic_as_separate=self.chk_ic_sep.GetValue(),
            sort_mode=sort_mode,
        )

    def _recompute_bom(self) -> None:
        components: List[BomComponent] = []
        if self.rb_sch.GetValue():
            sch_path = self.txt_sch_path.GetValue().strip()
            if not sch_path:
                self._rows = []
                self._refresh_grid()
                self.lbl_summary.SetLabel("Select a .kicad_sch file to extract BOM.")
                return
            try:
                components, tb = extract_from_schematic(sch_path)
                if not self._user_edited_title and tb.get("title"):
                    self._set_text_programmatic(self.txt_title, tb["title"], "_user_edited_title")
                if not self._user_edited_subtitle:
                    sub = tb.get("comment1") or tb.get("company") or ""
                    if sub:
                        self._set_text_programmatic(self.txt_subtitle, sub, "_user_edited_subtitle")
            except Exception as exc:
                wx.MessageBox(str(exc), "Schematic Read Error", wx.OK | wx.ICON_ERROR, self)
                return
        else:
            components = list(self._pcb_components)
            if not self._user_edited_title and self._pcb_meta.title:
                self._set_text_programmatic(self.txt_title, self._pcb_meta.title, "_user_edited_title")
            if not self._user_edited_subtitle and self._pcb_meta.subtitle:
                self._set_text_programmatic(self.txt_subtitle, self._pcb_meta.subtitle, "_user_edited_subtitle")

        opts = self._current_options()
        self._rows = build_bom_rows(
            components,
            options=opts,
            size_overrides=self._config.size_overrides,
        )
        self._refresh_grid()

    def _refresh_grid(self) -> None:
        cur_rows = self.grid.GetNumberRows()
        if cur_rows > 0:
            self.grid.DeleteRows(0, cur_rows)

        if self._rows:
            self.grid.AppendRows(len(self._rows))

        for r_idx, row in enumerate(self._rows):
            self.grid.SetCellValue(r_idx, 0, row.value)
            self.grid.SetCellValue(r_idx, 1, row.package)
            self.grid.SetCellValue(r_idx, 2, row.package_size)
            self.grid.SetCellValue(r_idx, 3, row.bom)
            self.grid.SetCellValue(r_idx, 4, str(row.qty))
            self.grid.SetCellValue(r_idx, 5, row.footprint)

            self.grid.SetCellAlignment(r_idx, 0, wx.ALIGN_LEFT, wx.ALIGN_CENTRE)
            self.grid.SetCellAlignment(r_idx, 1, wx.ALIGN_CENTRE, wx.ALIGN_CENTRE)
            self.grid.SetCellAlignment(r_idx, 2, wx.ALIGN_CENTRE, wx.ALIGN_CENTRE)
            self.grid.SetCellAlignment(r_idx, 3, wx.ALIGN_LEFT, wx.ALIGN_CENTRE)
            self.grid.SetCellAlignment(r_idx, 4, wx.ALIGN_CENTRE, wx.ALIGN_CENTRE)
            self.grid.SetCellAlignment(r_idx, 5, wx.ALIGN_LEFT, wx.ALIGN_CENTRE)
            self.grid.SetReadOnly(r_idx, 5, True)

        total_qty = sum(r.qty for r in self._rows)
        self.lbl_summary.SetLabel(
            f"{len(self._rows)} unique line item(s)  |  {total_qty} total component(s)"
        )
        self.grid.ForceRefresh()

    def _on_grid_cell_changed(self, evt: wx.grid.GridEvent) -> None:
        r_idx = evt.GetRow()
        c_idx = evt.GetCol()
        if not (0 <= r_idx < len(self._rows)):
            return

        new_val = self.grid.GetCellValue(r_idx, c_idx)
        row = self._rows[r_idx]

        if c_idx == 0:
            row.value = new_val
        elif c_idx == 1:
            row.package = new_val
        elif c_idx == 2:
            row.package_size = new_val.strip()
            if self.chk_remember_edits.GetValue() and row.footprint:
                self._config.size_overrides[row.footprint] = row.package_size
                save_config(self._config)
        elif c_idx == 3:
            row.bom = new_val
        elif c_idx == 4:
            try:
                parsed_qty = int(new_val.strip())
                if parsed_qty < 0:
                    raise ValueError
                row.qty = parsed_qty
            except ValueError:
                self.grid.SetCellValue(r_idx, 4, str(row.qty))
                wx.MessageBox("QUT. must be a valid non-negative integer.", "Invalid Quantity", wx.OK | wx.ICON_WARNING, self)
                return

        total_qty = sum(r.qty for r in self._rows)
        self.lbl_summary.SetLabel(
            f"{len(self._rows)} unique line item(s)  |  {total_qty} total component(s)"
        )

    def _on_clear_overrides(self, _evt: wx.CommandEvent) -> None:
        if not self._config.size_overrides:
            wx.MessageBox("No saved Package Size overrides found.", "Info", wx.OK | wx.ICON_INFORMATION, self)
            return
        self._config.size_overrides.clear()
        save_config(self._config)
        self._recompute_bom()

    def _persist_ui_config(self) -> None:
        opts = self._current_options()
        self._config.exclude_from_bom = opts.exclude_from_bom
        self._config.exclude_dnp = opts.exclude_dnp
        self._config.exclude_mechanical = opts.exclude_mechanical
        self._config.tht_label = opts.tht_label
        self._config.ic_as_separate = opts.ic_as_separate
        self._config.sort_mode = opts.sort_mode
        self._config.open_after_export = self.chk_open_after.GetValue()
        save_config(self._config)

    def _on_export(self, _evt: wx.CommandEvent) -> None:
        # Commit any active grid cell edit before reading rows
        if self.grid.IsCellEditControlEnabled():
            self.grid.DisableCellEditControl()

        out_path = self.txt_output.GetValue().strip()
        if not out_path:
            wx.MessageBox("Please specify an output .xlsx path.", "Missing Output Path", wx.OK | wx.ICON_WARNING, self)
            return
        if not out_path.lower().endswith(".xlsx"):
            out_path += ".xlsx"

        if not self._rows:
            res = wx.MessageBox(
                "The BOM table has 0 components. Export an empty BOM sheet anyway?",
                "Empty BOM",
                wx.YES_NO | wx.ICON_QUESTION,
                self,
            )
            if res != wx.YES:
                return

        try:
            Path(out_path).parent.mkdir(parents=True, exist_ok=True)
            write_bom_xlsx(
                out_path,
                self._rows,
                title=self.txt_title.GetValue().strip(),
                subtitle=self.txt_subtitle.GetValue().strip(),
            )
            self._persist_ui_config()
        except Exception as exc:
            wx.MessageBox(f"Failed to write Excel file:\n{exc}", "Export Error", wx.OK | wx.ICON_ERROR, self)
            return

        if self.chk_open_after.GetValue():
            try:
                _open_file_native(out_path)
            except Exception:
                wx.MessageBox(f"Exported successfully to:\n{out_path}", "BOM Exported", wx.OK | wx.ICON_INFORMATION, self)
        else:
            wx.MessageBox(f"Exported successfully to:\n{out_path}", "BOM Exported", wx.OK | wx.ICON_INFORMATION, self)

        self.Close()

    def _handle_close(self, _evt: wx.CloseEvent) -> None:
        if self._on_close is not None:
            self._on_close()
        self.Destroy()
