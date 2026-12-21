"""Builds the Sankey pages for one scenario: a port of AKBV.ahk's build.

It follows AKBV.ahk step by step, including the settings that carry over from
one page to the next (for example the position number format set by the PCN
pages), so the pages come out the same as the AutoHotkey build. Function names
match the AutoHotkey ones to make the two easy to compare.
"""

import os
import shutil
from pathlib import Path

from . import ahk, fund_list, paths, reference_data as ref
from .db import Database

RN = "\r\n"

POSITION_LABELS = "Permanent Part-Time|Permanent Full-Time|Non-Permanent"


BUDGET_PAGE = "plot-budget.html"   # the top page: operating and capital together


def menu_order(dept):
    """Index order: every "Department of ..." alphabetically, then all the others alphabetically."""
    name = dept["readable_name"]
    return (not name.startswith("Department of"), name.lower())


GO_UP_BUTTON = '<button onclick="goBack()"><< Go Up/Back One Level</button>&nbsp;|&nbsp;'


def tabs(n):
    return "\t" * n


def cln(text):
    return str(text).replace("'", "''")


def ahk_continuation(raw):
    """A "( ... )" continuation section: lines joined by `n, indentation kept, escapes applied."""
    text = raw
    for esc, char in (("`r", "\r"), ("`n", "\n"), ("`t", "\t"), ("`b", "\b"), ("`f", "\f"), ("``", "`")):
        text = text.replace(esc, char)
    return text


class BuildCancelled(Exception):
    pass


class Builder:
    def __init__(self, date_created, uid, progress=None, db=None,
                 builds_dir=None, project_files_dir=None, legfin_cache_dir=None,
                 fund_list_path=None):
        self.db = db or Database()
        self.date_created = date_created
        self.uid = uid
        self.progress = progress or (lambda message: None)
        self.messages = []           # what AKBV.ahk would have shown in message boxes
        self.builds_dir = Path(builds_dir or paths.BUILDS)
        self.project_files_dir = Path(project_files_dir or paths.PROJECT_FILES)
        self.legfin_cache_dir = Path(legfin_cache_dir or paths.LEGFIN_CACHE)
        # ABS fund list: types and names of funds newer than AKBV.ahk's built-in lists
        self.fund_list = fund_list.load(fund_list_path)
        self._operating_fund_names = None
        self.template = (paths.TEMPLATES / "template.html").read_text(encoding="utf-8")
        self.menu_template = (paths.TEMPLATES / "menu-template.html").read_text(encoding="utf-8")
        self.pages_written = 0

    def message(self, text):
        if text not in self.messages:  # AKBV.ahk showed a message box each time; once is enough here
            self.messages.append(text)

    # ------------------------------------------------------------------ start

    def run(self):
        """LV_DoubleClick() + start(). Returns the build folder."""
        scenario = self.db.scenario(self.date_created)
        if not scenario or "operating" not in scenario or "capital" not in scenario:
            raise ValueError(f"No scenario {self.date_created} in the database.")
        op, cap = scenario["operating"], scenario["capital"]
        self.operating_table = f"{self.date_created}_{op['scenario']}_1512"
        self.operating_scenario_name = f"{op['alias']} ({op['scenario']})"
        self.capital_table = f"{self.date_created}_{cap['scenario']}_272"
        self.capital_scenario_name = f"{cap['alias']} ({cap['scenario']})"

        self.set_misc_variables()
        self.needed_fund_codes = {}
        self.build_directory.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(paths.PLOTLY_JS, self.build_directory / "plotly-latest.min.js")
        for d in (self.csv_directory, self.legfin_directory, self.omb_directory):
            d.mkdir(parents=True, exist_ok=True)
        self.copy_project_files()

        self.InitializeDepartments()
        self.db.execute("BEGIN")     # capital rows are added for the build and rolled back after
        try:
            self.do_operating()
            self.do_capital()
        finally:
            self.db.execute("ROLLBACK")
        self.get_fund_sheets()
        self.progress(f"Done: {self.pages_written} pages.")
        return self.build_directory

    def set_misc_variables(self):
        self.format_mode = "dollars"
        self.show_values_in_labels = True
        self.menu_html = ""
        self.parent_levels = 0
        self.this_build_uid = self.uid
        self.build_directory = self.builds_dir / self.uid
        self.csv_directory = self.build_directory / "csv_files"
        self.legfin_directory = self.build_directory / "legfin_files"
        self.omb_directory = self.build_directory / "omb_files"
        self.add_project_links = False
        self.links = []
        self.hyperlink_ids = []
        self.nodes_columns = []
        self.nodes_all = []
        self.plotly_source = "plotly-latest.min.js"
        self.abs_department_name = ""
        self.html_color_legend = ahk_continuation(ref.HTML_COLOR_LEGEND_RAW)

    def InitializeDepartments(self):
        """One department per department number (DEPT_NUM) in the 1512 export, so a department that is new
        gets its pages and one that is gone gets none. The full name ("Department of Law") comes from the
        built-in list; a department it doesn't know shows its 1512 name."""
        self.department_list = [
            self.department_entry(num, abs_name)
            for num, abs_name in self.db.rows(
                f'SELECT DEPT_NUM, MIN(DEPT_NAME) FROM "{self.operating_table}" '
                f"WHERE LINE_TYPE != 'Capital' AND DEPT_NUM != '' GROUP BY DEPT_NUM;")]
        self.department_list.sort(key=menu_order)

    @staticmethod
    def department_entry(num, abs_name, readable=None):
        readable = readable or dict(ref.DEPARTMENTS).get(abs_name, abs_name)
        folder = ahk.lower(abs_name).replace(" ", "-").replace("&", "and")
        return {"num": str(num), "abs_name": abs_name, "readable_name": readable, "folder_name": folder}

    # ------------------------------------------------------------ project PDFs

    def copy_project_files(self):
        source = self.project_files_dir / self.date_created
        pdfs = sorted(source.glob("*.pdf")) if source.is_dir() else []
        if not pdfs:
            self.message("No project PDFs are stored for this scenario, so capital project links will not open.")
        for pdf in pdfs:
            shutil.copyfile(pdf, self.omb_directory / pdf.name)

    # ------------------------------------------------------------- fund sheets

    def get_fund_sheets(self):
        """Copy the scenario's saved fund sheets (pulled when it was imported) into the build."""
        from . import fund_sheets
        if not self.needed_fund_codes:
            return
        saved_dir = fund_sheets.scenario_dir(self.date_created, self.legfin_cache_dir)
        missing = fund_sheets.copy_saved(sorted(self.needed_fund_codes), saved_dir, self.legfin_directory)
        self.progress(f"Fund sheets: {len(self.needed_fund_codes) - len(missing)} copied from this scenario's saved sheets.")
        if missing:
            self.message("This scenario has no saved fund sheet for these funds, so their links will not open: "
                         + ", ".join(missing) + ". Click Refresh fund sheets for it on the home page, then build again.")

    # ----------------------------------------------------------------- sql bits

    def sum_sql(self, sum_column, filter_):
        rows = self.db.rows(f'SELECT SUM({sum_column}) AS Total FROM "{self.sql_table}" WHERE {filter_};')
        if not rows or rows[0][0] == "":
            return "0"
        return rows[0][0]

    def format_to_readable(self, value):
        if ahk.eq(self.format_mode, "dollars"):
            text = ahk.round_str(value, 1)
            readable = ""
            for i in range(len(text)):
                ch = text[len(text) - 1 - i]
                if i in (5, 8, 11, 14) and ch != "-":
                    readable = "," + readable
                readable = ch + readable
            return "$" + readable
        if ahk.eq(self.format_mode, "positions"):
            text = ahk.round_str(value)
            readable = ""
            for i in range(len(text)):
                if i in (3, 6, 9, 13):
                    readable = "," + readable
                readable = text[len(text) - 1 - i] + readable
            return readable
        self.message(f"Error in format_to_readable(value), format_mode not recognized: {self.format_mode}")
        return ""

    def fund_type(self, fund):
        code = str(fund)[:4]
        for codes, name in ((ref.UGF_FUND_CODES, "Unrestricted General Funds"),
                            (ref.DGF_FUND_CODES, "Designated General Funds"),
                            (ref.OTHER_FUND_CODES, "Other Funds"),
                            (ref.FEDERAL_FUND_CODES, "Federal Funds")):
            if code in codes:
                return name
        key = fund_list.type_key(self.fund_list.get(code))
        if key:
            return {"UGF": "Unrestricted General Funds", "DGF": "Designated General Funds",
                    "Other": "Other Funds", "Federal": "Federal Funds"}[key]
        self.message(f"fund_type: unable to determine fund type for: |{code}|{self.fund_list_hint(code)}")
        return "UNKNOWN"

    def fund_type_short(self, fund):
        code = str(fund)[:4]
        for codes, name in ((ref.UGF_FUND_CODES, "(UGF)"), (ref.DGF_FUND_CODES, "(DGF)"),
                            (ref.OTHER_FUND_CODES, "(O)"), (ref.FEDERAL_FUND_CODES, "(Fed)")):
            if code in codes:
                return name
        key = fund_list.type_key(self.fund_list.get(code))
        if key:
            return {"UGF": "(UGF)", "DGF": "(DGF)", "Other": "(O)", "Federal": "(Fed)"}[key]
        self.message(f"fund_type_short: unable to determine fund type for: |{code}|{self.fund_list_hint(code)}")
        return "(e:Unknown)"

    def translate_fund_to_operating(self, capital_fund):
        code = str(capital_fund)[:4]
        for capital, operating in ref.FUND_TRANSLATE:
            if ahk.eq(capital, code):
                return operating
        # A fund newer than AKBV.ahk's list: use the operating budget's name for it, so capital and
        # operating money from that fund meet in the same node; else the name in the ABS fund list.
        if self._operating_fund_names is None:
            self._operating_fund_names = {}
            for (report_line,) in self.db.rows(f'SELECT DISTINCT REPORT_LINE FROM "{self.operating_table}" '
                                               f"WHERE LINE_TYPE='Revenue'"):
                self._operating_fund_names.setdefault(report_line[:4], report_line)
        if code in self._operating_fund_names:
            return self._operating_fund_names[code]
        if code in self.fund_list:
            return f"{code} {self.fund_list[code]['LONG_NAME']}"
        self.message(f'translate_fund_to_operating: could not translate fund, "{code}".{self.fund_list_hint(code)}')
        return code

    def fund_list_hint(self, code):
        if not self.fund_list:
            return f" Save ABS {fund_list.EXPORTS} on the AKBV home page so new funds are recognized."
        return f" Fund {code} is not in the saved fund list either: save a new ABS {fund_list.EXPORTS}."

    @staticmethod
    def translate_color_column(column):
        return {"DEPT_NAME": "DEPT_NAME", "RDU_NAME": "RDU_NAME", "COMP_NAME": "RDU_NAME",
                "FUND_GROUP": "FUND_GROUP", "REPORT_LINE": "FUND_GROUP"}[column]

    # ------------------------------------------------------------------ colors

    def InitializeColors(self):
        palette = ref.COLOR_PALETTES[2 - 1]
        node_colors = [{"node_label": label, "node_color": color} for label, color in ref.FIXED_NODE_COLORS]
        departments = [r[0] for r in self.db.rows(f'SELECT DISTINCT "DEPT_NAME" FROM "{self.sql_table}";')]
        for dept in departments:
            node_colors.append({"node_label": dept, "node_color": "rgb(0,128,128)"})
        for dept in departments:
            rdus = [r[0] for r in self.db.rows(
                f'SELECT DISTINCT "RDU_NAME" FROM "{self.sql_table}" WHERE DEPT_NAME=?;', (dept,))]
            for j, rdu in enumerate(rdus):
                color = palette[j % len(palette)]
                node_colors.append({"node_department": dept, "node_label": rdu, "node_color": color})
                comps = [r[0] for r in self.db.rows(
                    f'SELECT DISTINCT "COMP_NAME" FROM "{self.sql_table}" WHERE RDU_NAME=?;', (rdu,))]
                for comp in comps:
                    node_colors.append({"node_department": dept, "node_label": comp, "node_color": color})
        self.node_color_list = node_colors
        self.link_color_list = [{"link_label": label, "link_color": color} for label, color in ref.LINK_COLORS]

    def NodeColor(self, needle):
        if ahk.instr(self.this_plot_name, "overview"):
            for value in self.node_color_list:
                if ahk.eq(value["node_label"], needle):
                    return value["node_color"]
        for value in self.node_color_list:
            if "node_department" in value:
                if ahk.eq(value["node_label"], needle) and ahk.eq(value["node_department"], self.abs_department_name):
                    return value["node_color"]
        for value in self.node_color_list:
            if ahk.eq(value["node_label"], needle):
                return value["node_color"]
        if ahk.instr(self.this_plot_name, "capital"):
            return "rgb(160,0,0)"
        if needle != "":
            self.message(f'NodeColor: no needle found: "{needle}"')
        return "rgb(120,120,120)"

    def LinkColor(self, needle):
        for value in self.link_color_list:
            if ahk.eq(value["link_label"], needle):
                return value["link_color"]
        self.message(f'LinkColor: no needle found: "{needle}"')
        return "rgba(0,0,96,0.2)"

    # ------------------------------------------------------------ nodes/links

    def column_number(self, column_name):
        for index, column in enumerate(self.nodes_columns):
            if ahk.eq(column["column_name"], column_name):
                return index
        return None

    def column_rows(self, column_name):
        index = self.column_number(column_name)
        return self.nodes_columns[index]["rows"] if index is not None else []

    def node_id(self, column_name, node_name):
        for value in self.column_rows(column_name):
            if ahk.eq(value["node_name"], node_name):
                return value["node_id"]
        self.message(f'sankey_object_node_id: unable to provide a node id for "{node_name}" in "{column_name}"')
        return ""

    def build_nodes_from_columns(self, *columns):
        node_id = 0
        self.nodes_columns = []
        self.nodes_all = []
        for current_column in columns:
            rows_out = []
            self.nodes_columns.append({"column_name": current_column, "rows": rows_out})
            result = self.db.rows(
                f'SELECT DISTINCT "{current_column}", SUM(SCEN1_AMOUNT) AS Total FROM "{self.sql_table}" '
                f'where {self.sql_filter} group by "{current_column}";')
            for name, total in result:
                if ahk.eq(self.format_mode, "dollars") and current_column in ("DEPT_NAME", "RDU_NAME", "COMP_NAME"):
                    line_type = "Capital" if ahk.eq(self.this_plot_name, "plot-capital") else "Revenue"
                    # A box is drawn per name, but names like "Commissioner's Office" are used in several
                    # departments. So add up the revenue of the RDU or component numbers (unique IDs) behind
                    # this box on this page, not of every row in the budget with this name. Department names
                    # are unique (and capital rows have no department number), so departments stay by name.
                    num = {"RDU_NAME": "RDU_NUM", "COMP_NAME": "COMP_NUM"}.get(current_column, current_column)
                    total = self.sum_sql("SCEN1_AMOUNT",
                        f"LINE_TYPE='{line_type}' AND {num} IN "
                        f"(SELECT {num} FROM \"{self.sql_table}\" WHERE {self.sql_filter} AND {current_column}='{cln(name)}')")
                project_link = ""
                if self.add_project_links and current_column in ("RDU_NAME", "COMP_NAME"):
                    num = "RDU" if current_column == "RDU_NAME" else "COMP"
                    found = self.db.rows(
                        f'SELECT {num}_NUM FROM "{self.sql_table}" WHERE {self.sql_filter} AND {current_column}=? LIMIT 1;',
                        (name,))
                    project_link = found[0][0] if found else ""
                color_cell = self.db.rows(
                    f'SELECT {self.translate_color_column(current_column)} FROM "{self.sql_table}" '
                    f'WHERE {self.sql_filter} AND {current_column}=? LIMIT 1;', (name,))
                color = self.NodeColor(color_cell[0][0] if color_cell else "")
                node = {"node_name": name, "node_rgb_color": color, "node_id": node_id,
                        "node_total": total, "node_project_link": project_link}
                rows_out.append(node)
                self.nodes_all.append(node)
                node_id += 1

    def _has_hyperlink(self, hyperlink_id):
        return any(ahk.eq(h["id"], hyperlink_id) for h in self.hyperlink_ids)

    def build_links(self, source_column, target_column, grouping_column, value_column, color_column, color_list,
                    add_source_node_links=False, add_target_node_links=False, is_child=False):
        result = self.db.rows(
            f'SELECT "{source_column}", "{target_column}", "{grouping_column}", SUM({value_column}) AS Total, '
            f'{color_column} AS ColorLookup FROM "{self.sql_table}" where {self.sql_filter} '
            f'GROUP BY "{source_column}", "{target_column}", "{grouping_column}";')
        for source, target, group, value, color_cell in result:
            if not ahk.greater_than_zero(value):
                continue
            link = {"link_source": self.node_id(source_column, source),
                    "link_target": self.node_id(target_column, target),
                    "link_value": value}
            if ahk.instr(POSITION_LABELS, group):
                self.format_mode = "positions"
                link["link_label"] = f"{self.format_to_readable(value)} in {target}<br />Type: {group}"
            elif ahk.eq(group, "Expenditure"):
                self.format_mode = "dollars"
                link["link_label"] = f"{self.format_to_readable(value)} in {target}<br />Expenditure: {target}"
            else:
                self.format_mode = "dollars"
                link["link_label"] = f"{self.format_to_readable(value)} to {target}<br />Fund Source: {group}"
                if grouping_column == "REPORT_LINE":
                    link["link_label"] += " " + self.fund_type_short(group)
            link["link_color"] = self.LinkColor(color_cell)
            self.links.append(link)

        if add_target_node_links:
            for (name,) in self.db.rows(f'SELECT DISTINCT "{target_column}" FROM "{self.sql_table}" WHERE {self.sql_filter};'):
                hyperlink_id = self.node_id(target_column, name)
                identifier = hyperlink_id
                if self.add_project_links:
                    rows = self.column_rows(target_column)
                    row = next((r for r in rows if ahk.eq(r["node_name"], name)), None)
                    identifier = "@@@OMBSOURCE@@@/" + (row["node_project_link"] if row else "") + ".pdf"
                if is_child:
                    identifier = "@@@" + name + "@@@"
                if not self._has_hyperlink(hyperlink_id):
                    self.hyperlink_ids.append({"id": hyperlink_id, "link_identifier_text": identifier})

        if add_source_node_links:
            for (name,) in self.db.rows(f'SELECT DISTINCT "{source_column}" FROM "{self.sql_table}" WHERE {self.sql_filter};'):
                hyperlink_id = self.node_id(source_column, name)
                identifier = hyperlink_id
                if source_column == "REPORT_LINE":
                    fund_code = name[:4]
                    if ahk.is_integer(fund_code):
                        identifier = "@@@LEGFINSOURCE@@@/" + fund_code + ".pdf"
                        self.needed_fund_codes[fund_code] = True
                        if not self._has_hyperlink(hyperlink_id):
                            self.hyperlink_ids.append({"id": hyperlink_id, "link_identifier_text": identifier})
                elif not self._has_hyperlink(hyperlink_id):
                    self.hyperlink_ids.append({"id": hyperlink_id, "link_identifier_text": identifier})

    # -------------------------------------------------------------- output

    def build_json(self):
        labels, colors, metas, xs, ys = ["label : ["], ["color : ["], ["meta  : ["], ["x  : ["], ["y  : ["]
        for node in self.nodes_all:
            if self.show_values_in_labels:
                labels.append(f'"{node["node_name"]}, {self.format_to_readable(node["node_total"])}", ')
            else:
                labels.append(f'"{node["node_name"]}", ')
            colors.append(f'"{node["node_rgb_color"]}", ')
            metas.append(f'"{node["node_id"]}", ')
            xs.append(f'/*{node["node_name"]}*/, ')
            ys.append(f'/*{node["node_name"]}*/, ')
        self.json_node_label = "".join(labels) + "],"
        self.json_node_color = "".join(colors) + "],"
        self.json_node_meta = "".join(metas) + "],"
        self.json_node_x = "".join(xs) + "],"
        self.json_node_y = "".join(ys) + "],"
        parts = {k: [f"{k} : ["] for k in ("source", "target", "value", "label", "color")}
        for link in self.links:
            parts["source"].append(f'"{link["link_source"]}", ')
            parts["target"].append(f'"{link["link_target"]}", ')
            parts["value"].append(f'"{link["link_value"]}", ')
            parts["label"].append(f'"{link["link_label"]}", ')
            parts["color"].append(f'"{link["link_color"]}", ')
        self.json_link_source = "".join(parts["source"]) + "],"
        self.json_link_target = "".join(parts["target"]) + "],"
        self.json_link_value = "".join(parts["value"]) + "],"
        self.json_link_label = "".join(parts["label"]) + "],"
        self.json_link_color = "".join(parts["color"]) + "],"

    def build_javascript(self):
        links, hovers = [], []
        for node in self.hyperlink_ids:
            text = str(node["link_identifier_text"])
            out = [f"case {node['id']}:{RN}"]
            if text == "https://omb.alaska.gov/ombfiles/":
                out.append(tabs(5) + "alert('OMB project file not available.'); \r\n")
            elif ahk.instr(text, "https://") or ahk.instr(text, "@@@OMBSOURCE@@@") or ahk.instr(text, "@@@LEGFINSOURCE@@@"):
                out.append(tabs(5) + f"window.open('{text}'); \r\n")
            elif ahk.eq(self.this_plot_name, "plot-budget"):
                out.append(tabs(5) + f"window.location.href = '{text}';\r\n")
            elif ahk.eq(self.this_plot_name, "plot-overview"):
                out.append(tabs(5) + "window.location.href = 'plot.html'; \r\n")
            elif ahk.instr(self.this_plot_name, "plot-statewide"):
                out.append(tabs(5) + f"window.location.href = '{text}/plot-overview.html';\r\n")
            else:
                out.append(tabs(5) + f"window.location.href = '{text}/{self.this_plot_name}.html';\r\n")
            out.append(tabs(5) + "break;\r\n")
            out.append(tabs(4))
            links.append("".join(out))
            hovers.append(f"case {node['id']}:\r\n" + tabs(5) + "data.event.srcElement.style.cursor = 'pointer';\r\n"
                          + tabs(5) + "break;\r\n" + tabs(4))
        self.javascript_links = "".join(links)
        self.javascript_hovers = "".join(hovers)
        self.hyperlink_ids = []

    def build_html(self):
        r = ahk.str_replace
        up = "../" * self.parent_levels
        html = self.template
        html = r(html, "@@@UID@@@", self.this_build_uid)
        html = r(html, "@@@PLOTLYSOURCE@@@", up + self.plotly_source)
        html = r(html, "@@@HTMLTITLE@@@", r(self.this_title, " <br />", ""))
        html = r(html, "@@@TITLE@@@", self.this_title)
        html = r(html, "@@@WIDTH@@@", self.this_width)
        html = r(html, "@@@HEIGHT@@@", self.this_height)
        html = r(html, "@@@SMALLHEIGHT@@@", self.this_small_height)
        html = r(html, "@@@XLHEIGHT@@@", self.this_xl_height)
        if not self.back_link:   # the top page: nothing above it
            html = r(html, GO_UP_BUTTON, "")
        html = r(html, "@@@BACKLINK@@@", self.back_link)
        html = r(html, "@@@NODELABEL@@@", self.json_node_label)
        html = r(html, "@@@NODECOLOR@@@", self.json_node_color)
        html = r(html, "@@@NODEMETA@@@", self.json_node_meta)
        html = r(html, "@@@NODEX@@@", self.json_node_x)
        html = r(html, "@@@NODEY@@@", self.json_node_y)
        html = r(html, "@@@LINKSOURCE@@@", self.json_link_source)
        html = r(html, "@@@LINKTARGET@@@", self.json_link_target)
        html = r(html, "@@@LINKVALUE@@@", self.json_link_value)
        html = r(html, "@@@LINKLABEL@@@", self.json_link_label)
        html = r(html, "@@@LINKCOLOR@@@", self.json_link_color)
        html = r(html, "@@@NODEJSCURSOR@@@", self.javascript_hovers)
        html = r(html, "@@@NODEJSLINK@@@", self.javascript_links)
        html = r(html, "@@@LEGFINSOURCE@@@", up + "legfin_files")
        html = r(html, "@@@OMBSOURCE@@@", up + "omb_files")
        # Plotly's own number format: a count on position pages, dollars everywhere else. Set per page, so
        # it doesn't carry over from whichever page was built before.
        value_format = ",f" if self.format_mode == "positions" else "$,.1f"
        html = r(html, "@@@VALUEFORMAT@@@", f'valueformat: "{value_format}",')
        if self.show_values_in_labels:
            html = r(html, "@@@NODEHOVERTEMPLATE@@@", 'hovertemplate: "%{label}<extra></extra>",')
        else:
            html = r(html, "@@@NODEHOVERTEMPLATE@@@", 'hovertemplate: "%{label}, %{value}<extra></extra>",')
        if not ahk.instr(str(self.this_output_file), "plot-pcn.html"):
            html = r(html, "@@@LEGENDHTML@@@", self.html_color_legend)
            html = r(html, "@@@UGFCOLOR@@@", self.NodeColor("Unrestricted General Funds"))
            html = r(html, "@@@DGFCOLOR@@@", self.NodeColor("Designated General Funds"))
            html = r(html, "@@@OTHERCOLOR@@@", self.NodeColor("Other Funds"))
            html = r(html, "@@@FEDCOLOR@@@", self.NodeColor("Federal Funds"))
        else:
            html = r(html, "@@@LEGENDHTML@@@", "")
        self.write(self.this_output_file, html)
        self.links = []

    def build_html_menu(self):
        r = ahk.str_replace
        html = r(self.menu_template, "@@@UID@@@", self.this_build_uid)
        html = r(html, "@@@PLOTLYSOURCE@@@", "../" * self.parent_levels + self.plotly_source)
        html = r(html, "@@@HTMLTITLE@@@", r(self.this_title, " <br />", ""))
        html = r(html, "@@@MENU-HTML@@@", self.menu_html)
        self.write(self.this_output_file, html)
        self.links = []

    def write(self, path, text):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        self.pages_written += 1
        if self.pages_written % 50 == 0:
            self.progress(f"{self.pages_written} pages written...")

    def replace_in_file(self, path, needle, replacement):
        text = Path(path).read_text(encoding="utf-8")
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(ahk.str_replace(text, needle, replacement))

    def page(self):
        self.build_json()
        self.build_javascript()
        self.build_html()

    # ------------------------------------------------------------ operating

    def do_operating(self):
        self.progress("Building the operating budget pages...")
        self.sql_table = self.operating_table
        self.this_scenario_name = self.operating_scenario_name
        self.this_plot_name = "plot-statewide"
        self.this_output_file = self.build_directory / (self.this_plot_name + ".html")
        statewide_output_file = self.this_output_file
        self.this_plot_title = "Statewide (including duplicative fund sources, inter-agency spend)"
        total = self.format_to_readable(self.sum_sql("SCEN1_AMOUNT", "LINE_TYPE='Revenue'"))
        self.this_title = f"{self.this_scenario_name} <br /> {self.this_plot_title} ({total})"
        self.show_values_in_labels = True
        self.format_mode = "dollars"
        self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1000", "1150", "800", "2000"
        self.back_link = BUDGET_PAGE
        self.db.execute(f'DELETE FROM "{self.operating_table}" WHERE LINE_TYPE=\'Capital\';')

        self.InitializeColors()
        self.sql_filter = "LINE_TYPE='Revenue'"
        self.build_nodes_from_columns("DEPT_NAME", "FUND_GROUP")
        self.build_links("FUND_GROUP", "DEPT_NAME", "FUND_GROUP", "SCEN1_AMOUNT", "FUND_GROUP", 1, False, True, True)
        self.page()
        self.menu_html_1()

        for key, dept in enumerate(self.department_list, start=1):
            self.progress(f"Operating: {dept['readable_name']}")
            n = key + 1
            self.menu_html += '<div class="card">' + RN
            self.menu_html += f'<div class="card-header" id="heading_{n}">' + RN
            self.menu_html += '<h2 class="mb-0">' + RN
            self.menu_html += (f'<button class="btn btn-link collapsed" type="button" data-toggle="collapse" '
                               f'data-target="#collapse_{n}" aria-expanded="true" aria-controls="collapse_{n}">' + RN)
            self.menu_html += dept["readable_name"] + RN
            self.menu_html += '</button>' + RN
            self.menu_html += '</h2>' + RN
            self.menu_html += '</div>' + RN
            self.menu_html += (f'<div id="collapse_{n}" class="collapse" aria-labelledby="heading_{n}" '
                               f'data-parent="#accordionDepartments">' + RN)
            self.menu_html += '<div class="card-body">' + RN
            self.replace_in_file(statewide_output_file, "@@@" + dept["abs_name"] + "@@@", dept["folder_name"])
            self.build_department_sankey(dept["abs_name"], dept["readable_name"], dept["folder_name"])
            self.build_department_overview_sankey(dept["abs_name"], dept["readable_name"], dept["folder_name"])
            self.build_department_pcn_sankey(dept["abs_name"], dept["readable_name"], dept["folder_name"])
            self.menu_html += ("</div>" + RN) * 3
        self.menu_html += ("</div>" + RN) * 2
        self.this_output_file = self.build_directory / "index.html"
        self.build_html_menu()

    def menu_html_1(self):
        m = '<div style="margin:auto; width:600px; text-align: center;">' + RN
        m += f'<div class="abs-scenario"><h2>{self.this_scenario_name}</h2></div>' + RN
        m += '<div class="accordion" id="accordionDepartments">' + RN
        m += '<div class="card">' + RN
        m += '<div class="card-header" id="heading_1">' + RN
        m += '<h2 class="mb-0">' + RN
        m += ('<button class="btn btn-link collapsed" type="button" data-toggle="collapse" data-target="#collapse_1" '
              'aria-expanded="true" aria-controls="collapse_1">' + RN)
        m += 'Statewide Fund Group Overview' + RN
        m += '</button>' + RN
        m += '</h2>' + RN
        m += '</div>' + RN
        m += '<div id="collapse_1" class="collapse" aria-labelledby="heading_1" data-parent="#accordionDepartments">' + RN
        m += '<div class="card-body">' + RN
        m += f'<div><a href="{self.this_plot_name}.html">Statewide Operating Budget</a></div>' + RN
        m += f'<div><a href="{BUDGET_PAGE}">Statewide Operating and Capital Budget</a></div>' + RN
        m += '<div><a href="index-capital.html">Capital Budget index</a></div>' + RN
        m += '</div>' + RN
        m += '</div>' + RN
        m += '</div>' + RN
        self.menu_html += m

    def build_department_sankey(self, department_abs, department_readable, department_folder):
        self.parent_levels = 1
        self.this_plot_name = "plot"
        self.format_mode = "dollars"
        self.abs_department_name = department_abs
        sum_filter = f"DEPT_NAME='{department_abs}' AND LINE_TYPE='Expenditure'"
        plot_total = self.format_to_readable(self.sum_sql("SCEN1_AMOUNT", sum_filter))
        self.this_plot_title = f"{department_readable} (Fund > Results Delivery Unit > Component)"
        self.this_title = f"{self.this_scenario_name} <br /> {self.this_plot_title} ({plot_total})"
        self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1200", "1150", "800", "2000"
        self.back_link = "plot-overview.html"
        (self.build_directory / department_folder).mkdir(parents=True, exist_ok=True)
        self.this_output_file = self.build_directory / department_folder / (self.this_plot_name + ".html")
        self.menu_html += f'<div><a href="{department_folder}/{self.this_plot_name}.html">Operating Budget</a></div>' + RN
        self.department_output_file = self.this_output_file

        self.sql_filter = f"LINE_TYPE='Revenue' AND DEPT_NAME='{department_abs}'"
        self.build_nodes_from_columns("RDU_NAME", "COMP_NAME", "REPORT_LINE")
        self.build_links("REPORT_LINE", "RDU_NAME", "REPORT_LINE", "SCEN1_AMOUNT", "FUND_GROUP", 1, True, True, False)
        self.build_links("RDU_NAME", "COMP_NAME", "REPORT_LINE", "SCEN1_AMOUNT", "FUND_GROUP", 1, False, True, True)
        self.page()

        for node in list(self.column_rows("RDU_NAME")):
            self.build_rdu_sankey(node["node_name"], Path(department_folder) / str(node["node_id"]), node["node_id"])

    def build_rdu_sankey(self, sub_rdu_name, sub_folder, parent_folder):
        self.parent_levels = 2
        self.abs_rdu_name = sub_rdu_name
        dept = self.abs_department_name
        sum_filter = f"DEPT_NAME='{dept}' AND RDU_NAME='{cln(sub_rdu_name)}' AND LINE_TYPE='Expenditure'"
        plot_total = self.format_to_readable(self.sum_sql("SCEN1_AMOUNT", sum_filter))
        self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1000", "800", "600", "1600"
        self.back_link = "../" + self.this_plot_name + ".html"
        self.this_output_file = self.build_directory / sub_folder / (self.this_plot_name + ".html")
        self.this_title = f"{self.this_scenario_name} <br /> {sub_rdu_name} (Fund > Component > Expenditure Line) ({plot_total})"
        (self.build_directory / sub_folder).mkdir(parents=True, exist_ok=True)

        rdu = cln(sub_rdu_name)
        self.sql_filter = f"(LINE_TYPE='Revenue' OR LINE_TYPE='Expenditure') AND DEPT_NAME='{dept}' AND RDU_NAME='{rdu}'"
        self.build_nodes_from_columns("COMP_NAME", "REPORT_LINE")
        self.sql_filter = f"(LINE_TYPE='Revenue') AND DEPT_NAME='{dept}' AND RDU_NAME='{rdu}'"
        self.build_links("REPORT_LINE", "COMP_NAME", "REPORT_LINE", "SCEN1_AMOUNT", "FUND_GROUP", 1, True, False, False)
        self.sql_filter = f"(LINE_TYPE='Expenditure') AND DEPT_NAME='{dept}' AND RDU_NAME='{rdu}'"
        self.build_links("COMP_NAME", "REPORT_LINE", "LINE_TYPE", "SCEN1_AMOUNT", "LINE_TYPE", 1, True, False)
        self.page()

        for node in list(self.column_rows("COMP_NAME")):
            self.replace_in_file(self.department_output_file, "@@@" + node["node_name"] + "@@@",
                                 f"{parent_folder}/{node['node_id']}")
            self.build_component_sankey(node["node_name"], Path(sub_folder) / str(node["node_id"]))

    def build_component_sankey(self, sub_component_name, sub_folder):
        self.parent_levels = 3
        dept, rdu, comp = self.abs_department_name, cln(self.abs_rdu_name), cln(sub_component_name)
        sum_filter = f"DEPT_NAME='{dept}' AND RDU_NAME='{rdu}' AND COMP_NAME='{comp}' AND LINE_TYPE='Expenditure'"
        plot_total = self.format_to_readable(self.sum_sql("SCEN1_AMOUNT", sum_filter))
        self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1000", "400", "400", "800"
        self.back_link = "../" + self.this_plot_name + ".html"
        self.this_output_file = self.build_directory / sub_folder / (self.this_plot_name + ".html")
        self.this_title = f"{self.this_scenario_name} <br /> {sub_component_name} (Fund > Component > Expenditure Line) ({plot_total})"
        (self.build_directory / sub_folder).mkdir(parents=True, exist_ok=True)

        base = f"DEPT_NAME='{dept}' AND RDU_NAME='{rdu}' AND COMP_NAME='{comp}'"
        self.sql_filter = f"(LINE_TYPE='Revenue' OR LINE_TYPE='Expenditure') AND {base}"
        self.build_nodes_from_columns("COMP_NAME", "REPORT_LINE")
        self.sql_filter = f"(LINE_TYPE='Revenue') AND {base}"
        self.build_links("REPORT_LINE", "COMP_NAME", "REPORT_LINE", "SCEN1_AMOUNT", "FUND_GROUP", 1, True, False)
        self.sql_filter = f"(LINE_TYPE='Expenditure') AND {base}"
        self.build_links("COMP_NAME", "REPORT_LINE", "LINE_TYPE", "SCEN1_AMOUNT", "LINE_TYPE", 1, False, False)
        self.page()

    def build_department_overview_sankey(self, department_abs, department_readable, department_folder):
        self.parent_levels = 1
        self.this_plot_name = "plot-overview"
        self.abs_department_name = department_abs
        self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1200", "600", "400", "800"
        self.back_link = "../plot-statewide.html"
        self.this_plot_title = f"{department_readable} (Fund > Fund Group > Department > Expenditure Line)"
        total = self.format_to_readable(self.sum_sql(
            "SCEN1_AMOUNT", f"DEPT_NAME='{department_abs}' AND LINE_TYPE='Expenditure'"))
        self.this_title = f"{self.this_scenario_name} <br /> {self.this_plot_title} ({total})"
        self.this_output_file = self.build_directory / department_folder / (self.this_plot_name + ".html")

        self.sql_filter = f"(LINE_TYPE='Revenue' OR LINE_TYPE='Expenditure') AND DEPT_NAME='{department_abs}'"
        self.build_nodes_from_columns("DEPT_NAME", "RDU_NAME", "REPORT_LINE", "FUND_GROUP")
        self.sql_filter = f"(LINE_TYPE='Revenue') AND DEPT_NAME='{department_abs}'"
        self.build_links("REPORT_LINE", "FUND_GROUP", "REPORT_LINE", "SCEN1_AMOUNT", "FUND_GROUP", 1, True, False)
        self.build_links("FUND_GROUP", "DEPT_NAME", "FUND_GROUP", "SCEN1_AMOUNT", "FUND_GROUP", 1, False, True, True)
        self.sql_filter = f"(LINE_TYPE='Expenditure') AND DEPT_NAME='{department_abs}'"
        self.build_links("DEPT_NAME", "REPORT_LINE", "LINE_TYPE", "SCEN1_AMOUNT", "LINE_TYPE", 1, False, False)
        self.page()
        self.menu_html += f'<div><a href="{department_folder}/{self.this_plot_name}.html">Department Overview</a></div>' + RN

    def build_department_pcn_sankey(self, department_abs, department_readable, department_folder):
        self.parent_levels = 1
        self.format_mode = "positions"
        self.show_values_in_labels = True
        self.abs_department_name = department_abs
        sum_filter = f"DEPT_NAME='{department_abs}' AND LINE_TYPE='Position Count'"
        plot_total = self.format_to_readable(self.sum_sql("SCEN1_AMOUNT", sum_filter))
        self.this_plot_name = "plot-pcn"
        self.this_plot_title = f"{department_readable} Positions"
        self.this_title = f"{self.this_scenario_name} <br /> {self.this_plot_title} ({plot_total} positions)"
        self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1000", "500", "500", "1000"
        self.back_link = "../index.html"
        self.this_output_file = self.build_directory / department_folder / (self.this_plot_name + ".html")
        self.menu_html += f'<div><a href="{department_folder}/{self.this_plot_name}.html">Budgeted Positions</a></div>' + RN
        self.department_output_file = self.this_output_file

        self.sql_filter = sum_filter
        self.build_nodes_from_columns("RDU_NAME", "REPORT_LINE")
        self.build_links("REPORT_LINE", "RDU_NAME", "REPORT_LINE", "SCEN1_AMOUNT", "REPORT_LINE", 1, False, True)
        self.page()
        for node in list(self.column_rows("RDU_NAME")):
            self.build_pcn_rdu_sankey(node["node_name"], Path(department_folder) / str(node["node_id"]))

    def build_pcn_rdu_sankey(self, sub_rdu_name, sub_folder):
        self.parent_levels = 2
        self.abs_rdu_name = sub_rdu_name
        sum_filter = (f"DEPT_NAME='{self.abs_department_name}' AND RDU_NAME='{cln(sub_rdu_name)}' "
                      f"AND LINE_TYPE='Position Count'")
        plot_total = self.format_to_readable(self.sum_sql("SCEN1_AMOUNT", sum_filter))
        self.this_title = f"{self.this_scenario_name} <br /> {sub_rdu_name} ({plot_total} positions)"
        self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1000", "500", "500", "1000"
        self.this_output_file = self.build_directory / sub_folder / (self.this_plot_name + ".html")
        self.back_link = "../" + self.this_plot_name + ".html"
        self.sql_filter = sum_filter
        self.build_nodes_from_columns("COMP_NAME", "REPORT_LINE")
        self.build_links("REPORT_LINE", "COMP_NAME", "REPORT_LINE", "SCEN1_AMOUNT", "REPORT_LINE", 1, False, True)
        self.page()
        for node in list(self.column_rows("COMP_NAME")):
            self.build_pcn_component_sankey(node["node_name"], Path(sub_folder) / str(node["node_id"]))

    def build_pcn_component_sankey(self, sub_component_name, sub_folder):
        self.parent_levels = 3
        sum_filter = (f"DEPT_NAME='{self.abs_department_name}' AND RDU_NAME='{cln(self.abs_rdu_name)}' "
                      f"AND COMP_NAME='{cln(sub_component_name)}' AND LINE_TYPE='Position Count'")
        plot_total = self.format_to_readable(self.sum_sql("SCEN1_AMOUNT", sum_filter))
        self.this_title = f"{self.this_scenario_name} <br /> {sub_component_name} ({plot_total} positions)"
        self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1000", "500", "500", "1000"
        self.this_output_file = self.build_directory / sub_folder / (self.this_plot_name + ".html")
        self.sql_filter = sum_filter
        self.build_nodes_from_columns("COMP_NAME", "REPORT_LINE")
        self.build_links("REPORT_LINE", "COMP_NAME", "REPORT_LINE", "SCEN1_AMOUNT", "REPORT_LINE", 1, False, True)
        (self.build_directory / sub_folder).mkdir(parents=True, exist_ok=True)
        self.page()

    # -------------------------------------------------------------- capital

    def do_capital(self):
        self.progress("Building the capital budget pages...")
        department_column, entry_type_column, reference_number_column = 6, 10, 4
        parent_reference_number_column, project_title_column = 22, 11
        self.this_scenario_name = self.capital_scenario_name
        self.db.execute(f'DELETE FROM "{self.operating_table}" WHERE LINE_TYPE=\'Capital\';')

        names, rows = self.db.rows_with_names(f'SELECT * FROM "{self.capital_table}";')
        fund_column_min = 46
        if names[fund_column_min - 1] != "1002 Fed Rcpts":
            raise ValueError(f'Unexpected column name "{names[fund_column_min - 1]}" in the 272 export where '
                             f'"1002 Fed Rcpts" was expected. The ABS export layout may have changed.')

        def col(row, n):
            return row[n - 1]

        by_refnum = {}
        for row in rows:
            by_refnum.setdefault(col(row, reference_number_column), row)

        # The 272 names departments differently ("Department of Law" for the 1512's "Law"), so match them
        # by department number, which both exports share. A number the 1512 doesn't have keeps its 272 name.
        dept_num_index = [n.lower() for n in names].index("dept_num")
        operating_by_num = {d["num"]: d for d in self.department_list}
        capital_by_num = {}
        for row in rows:
            num = str(row[dept_num_index]).strip()
            if num and num not in capital_by_num:
                capital_by_num[num] = operating_by_num.get(num) or self.department_entry(
                    num, col(row, department_column), col(row, department_column))
        self.capital_department_list = sorted(capital_by_num.values(), key=menu_order)

        inserts = []
        for row in rows:
            entry_type = col(row, entry_type_column).strip()
            if ahk.eq(entry_type, "AP*"):
                continue
            if ahk.eq(entry_type, "AP"):
                appropriation = col(row, project_title_column)
                allocation = ""
                rdu_ref = col(row, reference_number_column)
                comp_ref = ""
            else:
                parent = by_refnum.get(col(row, parent_reference_number_column))
                if parent is None:
                    raise ValueError(f"Allocation {col(row, reference_number_column)} has no appropriation "
                                     f"{col(row, parent_reference_number_column)} in the 272 export.")
                appropriation = col(parent, project_title_column)
                allocation = col(row, project_title_column)
                rdu_ref = col(parent, reference_number_column)
                comp_ref = col(row, reference_number_column)
            for index in range(fund_column_min - 1, len(names)):
                value = row[index]
                if ahk.greater_than_zero(value):
                    amount = repr(ahk.as_number(value) / 1000)
                    fund = self.translate_fund_to_operating(names[index])
                    dept = capital_by_num.get(str(row[dept_num_index]).strip())
                    inserts.append((dept["abs_name"] if dept else col(row, department_column), appropriation, rdu_ref, allocation, comp_ref,
                                    fund, "Capital", self.fund_type(fund), amount))
        self.db.conn.executemany(
            f'INSERT INTO "{self.operating_table}" ("DEPT_NAME","RDU_NAME","RDU_NUM","COMP_NAME","COMP_NUM",'
            f'"REPORT_LINE","LINE_TYPE","FUND_GROUP","SCEN1_AMOUNT") VALUES (?,?,?,?,?,?,?,?,?)', inserts)
        self.build_capital_overview()
        self.build_budget_overview()
        self.build_capital_department()
        self.db.execute(f'DELETE FROM "{self.operating_table}" WHERE LINE_TYPE=\'Capital\';')

    def build_budget_overview(self):
        """The top page: fund groups (UGF, DGF, Other, Federal) into Operating and Capital. Clicking
        Operating or Capital opens that statewide page; it has no Go Up, as nothing is above it.
        The pages built after it carry settings over from the pages before (as AKBV.ahk did), so every
        setting is put back afterwards and those pages come out exactly as before."""
        saved = dict(self.__dict__)
        try:
            self._build_budget_overview()
        finally:
            keep = {k: getattr(self, k) for k in ("pages_written", "messages", "needed_fund_codes")}
            self.__dict__.clear()
            self.__dict__.update(saved)
            self.__dict__.update(keep)

    def _build_budget_overview(self):
        self.parent_levels = 0
        self.sql_table = self.operating_table
        self.format_mode = "dollars"
        self.show_values_in_labels = True
        self.this_plot_name = "plot-budget"
        self.this_plot_title = "Statewide Operating and Capital (including duplicative fund sources, inter-agency spend)"
        self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1000", "575", "400", "1000"
        self.back_link = ""
        self.this_output_file = self.build_directory / BUDGET_PAGE
        sides = (("Operating", "Revenue", "plot-statewide.html"), ("Capital", "Capital", "plot-capital.html"))
        totals = {}
        for name, line_type, _ in sides:
            for group, value in self.db.rows(
                    f'SELECT FUND_GROUP, SUM(SCEN1_AMOUNT) FROM "{self.sql_table}" WHERE LINE_TYPE=? '
                    f'GROUP BY FUND_GROUP;', (line_type,)):
                if ahk.greater_than_zero(value):
                    totals[(group, name)] = value
        groups = sorted({group for group, _ in totals})          # same order as the statewide pages
        self.nodes_columns, self.nodes_all, self.links, self.hyperlink_ids = [], [], [], []
        group_rows, side_rows = [], []
        self.nodes_columns = [{"column_name": "FUND_GROUP", "rows": group_rows},
                              {"column_name": "BUDGET", "rows": side_rows}]
        for group in groups:
            total = sum(ahk.as_number(v) for (g, _), v in totals.items() if g == group)
            node = {"node_name": group, "node_rgb_color": self.NodeColor(group), "node_id": len(self.nodes_all),
                    "node_total": total, "node_project_link": ""}
            group_rows.append(node)
            self.nodes_all.append(node)
        for name, _, page in sides:
            total = sum(ahk.as_number(v) for (_, n), v in totals.items() if n == name)
            if not ahk.greater_than_zero(total):
                continue
            node = {"node_name": name, "node_rgb_color": "rgb(0,128,128)", "node_id": len(self.nodes_all),
                    "node_total": total, "node_project_link": ""}
            side_rows.append(node)
            self.nodes_all.append(node)
            self.hyperlink_ids.append({"id": node["node_id"], "link_identifier_text": page})
        for (group, name), value in totals.items():
            self.links.append({"link_source": self.node_id("FUND_GROUP", group),
                               "link_target": self.node_id("BUDGET", name), "link_value": value,
                               "link_label": f"{self.format_to_readable(value)} to {name}<br />Fund Source: {group}",
                               "link_color": self.LinkColor(group)})
        grand_total = self.format_to_readable(sum(ahk.as_number(v) for v in totals.values()))
        self.this_title = (f"{self.operating_scenario_name} / {self.capital_scenario_name} <br /> "
                           f"{self.this_plot_title} ({grand_total})")
        self.page()

    def build_capital_overview(self):
        self.parent_levels = 0
        self.sql_table = self.operating_table
        self.this_scenario_name = self.capital_scenario_name
        self.format_mode = "dollars"
        self.this_plot_name = "plot-capital"
        self.this_plot_title = "Statewide (including duplicative fund sources, inter-agency spend)"
        plot_total = self.format_to_readable(self.sum_sql("SCEN1_AMOUNT", "LINE_TYPE='Capital'"))
        self.this_title = f"{self.this_scenario_name} <br /> {self.this_plot_title} ({plot_total})"
        self.this_width, self.this_height, self.this_small_height = "1000", "1150", "800"
        self.back_link = BUDGET_PAGE
        self.this_output_file = self.build_directory / (self.this_plot_name + ".html")
        self.statewide_capital_output_file = self.this_output_file
        self.sql_filter = "LINE_TYPE='Capital'"
        self.build_nodes_from_columns("DEPT_NAME", "FUND_GROUP")
        self.build_links("FUND_GROUP", "DEPT_NAME", "FUND_GROUP", "SCEN1_AMOUNT", "FUND_GROUP", 1, False, True, True)
        self.page()
        self.menu_html_2()

    def menu_html_2(self):
        m = '<div style="margin:auto; width:600px; text-align: center;">' + RN
        m += f'<div class="abs-scenario"><h2>{self.this_scenario_name}</h2></div>' + RN
        m += '<div class="accordion" id="accordionDepartments">' + RN
        m += '<div class="card">' + RN
        m += '<div class="card-header" id="heading_1">' + RN
        m += '<h2 class="mb-0">' + RN
        m += ('<button class="btn btn-link collapsed" type="button" data-toggle="collapse" data-target="#collapse_1" '
              'aria-expanded="true" aria-controls="collapse_1">' + RN)
        m += 'Statewide Fund Group Overview' + RN
        m += '</button>' + RN
        m += '</h2>' + RN
        m += '</div>' + RN
        m += '<div id="collapse_1" class="collapse" aria-labelledby="heading_1" data-parent="#accordionDepartments">' + RN
        m += '<div class="card-body">' + RN
        m += f'<div><a href="{self.this_plot_name}.html">Statewide Capital Budget</a></div>' + RN
        m += f'<div><a href="{BUDGET_PAGE}">Statewide Operating and Capital Budget</a></div>' + RN
        m += '<div><a href="index.html">Operating Budget index</a></div>' + RN
        m += '</div>' + RN
        m += '</div>' + RN
        m += '</div>' + RN
        self.menu_html = m

    def menu_html_3(self, key, dept):
        n = key + 1
        m = '<div class="card">' + RN
        m += f'<div class="card-header" id="heading_{n}">' + RN
        m += '<h2 class="mb-0">' + RN
        m += (f'<button class="btn btn-link collapsed" type="button" data-toggle="collapse" data-target="#collapse_{n}" '
              f'aria-expanded="true" aria-controls="collapse_{n}">' + RN)
        m += dept["readable_name"] + RN
        m += '</button>' + RN
        m += '</h2>' + RN
        m += '</div>' + RN
        m += (f'<div id="collapse_{n}" class="collapse" aria-labelledby="heading_{n}" '
              f'data-parent="#accordionDepartments">' + RN)
        m += '<div class="card-body">' + RN
        m += f'<a href="{dept["folder_name"]}/{self.this_plot_name}.html">Capital Budget</a>' + RN
        m += '</div>' + RN
        m += '</div>' + RN
        m += '</div>' + RN
        self.menu_html += m

    def build_capital_department(self):
        for key, dept in enumerate(self.capital_department_list, start=1):
            self.replace_in_file(self.statewide_capital_output_file, "@@@" + dept["abs_name"] + "@@@",
                                 dept["folder_name"])
            self.sql_filter = f"LINE_TYPE='Capital' AND DEPT_NAME='{dept['abs_name']}'"
            sum_filter = self.sql_filter
            if not ahk.greater_than_zero(self.sum_sql("SCEN1_AMOUNT", sum_filter)):
                continue
            self.progress(f"Capital: {dept['readable_name']}")
            self.menu_html_3(key, dept)
            self.parent_levels = 1
            self.this_plot_name = "plot-capital"
            self.add_project_links = True
            self.this_plot_title = f"{dept['readable_name']} (Fund / Appropriation / Allocation)"
            plot_total = self.format_to_readable(self.sum_sql("SCEN1_AMOUNT", sum_filter))
            self.this_title = f"{self.this_scenario_name} <br /> {self.this_plot_title} ({plot_total})"
            self.this_width, self.this_height, self.this_small_height, self.this_xl_height = "1200", "800", "600", "1600"
            self.back_link = "../plot-capital.html"
            (self.build_directory / dept["folder_name"]).mkdir(parents=True, exist_ok=True)
            self.this_output_file = self.build_directory / dept["folder_name"] / (self.this_plot_name + ".html")
            self.build_nodes_from_columns("RDU_NAME", "COMP_NAME", "REPORT_LINE")
            self.build_links("REPORT_LINE", "RDU_NAME", "REPORT_LINE", "SCEN1_AMOUNT", "FUND_GROUP", 1, True, True)
            self.sql_filter = self.sql_filter + " AND COMP_NAME !=''"
            self.build_links("RDU_NAME", "COMP_NAME", "REPORT_LINE", "SCEN1_AMOUNT", "FUND_GROUP", 1, False, True)
            if len(self.nodes_columns) > 1 and len(self.nodes_columns[1]["rows"]) > 25:
                self.this_height = str(len(self.nodes_columns[1]["rows"]) * 20)
                self.this_xl_height = str(int(self.this_height) * 2)
            elif self.nodes_columns and len(self.nodes_columns[0]["rows"]) > 25:
                self.this_height = str(len(self.nodes_columns[0]["rows"]) * 20)
                self.this_xl_height = str(int(self.this_height) * 2)
            self.page()

        self.parent_levels = 0
        self.menu_html += "</div>" + RN + "</div>" + RN
        self.this_output_file = self.build_directory / "index-capital.html"
        self.build_html_menu()
