#!/usr/bin/env python
# coding=utf-8
'''
Copyright (C)
2009 Sascha Poczihoski, sascha@junktech.de
Original author.

2013 Roger Jeurissen, roger@acfd-consultancy.nl
Added dangling labels and inside/outside scale features.

2015 Paul Rogalinski, pulsar@codewut.de
Adapted Inkscape 0.91 API changes.

2015 Bit Barrel Media, bitbarrelmedia -at- gmail dot com
- Changed UI and added label offset, bbox reference, stroke widths,
  perpendicular line, math expressions, flip label, etc.

2020 Neon22 github
- Migrated to Inkscape 1.0

This program is free software; you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by
the Free Software Foundation; either version 2 of the License, or
(at your option) any later version.

This program is distributed in the hope that it will be useful,
but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with this program; if not, write to the Free Software
Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
'''

import ast
import math
import operator

import inkex
from lxml import etree

_SAFE_BINOPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.Pow: operator.pow,
}

_SAFE_UNARYOPS = {
    ast.UAdd: operator.pos,
    ast.USub: operator.neg,
}

_SAFE_FUNCS = {
    "abs": abs,
    "round": round,
    "min": min,
    "max": max,
    "int": int,
    "float": float,
    "sqrt": math.sqrt,
    "sin": math.sin,
    "cos": math.cos,
    "tan": math.tan,
    "log": math.log,
    "log10": math.log10,
    "floor": math.floor,
    "ceil": math.ceil,
}

_SAFE_CONSTS = {
    "pi": math.pi,
    "e": math.e,
}


def safe_eval_label_expr(expr, n):
    """Safely evaluate a numeric expression using variable `n` without eval()."""
    expr = (expr or "").strip()
    if not expr:
        return n

    def _eval(node):
        if isinstance(node, ast.Expression):
            return _eval(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.Name):
            if node.id == "n":
                return n
            if node.id in _SAFE_CONSTS:
                return _SAFE_CONSTS[node.id]
            raise ValueError(f"Disallowed name: {node.id}")
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_UNARYOPS:
            return _SAFE_UNARYOPS[type(node.op)](_eval(node.operand))
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_BINOPS:
            return _SAFE_BINOPS[type(node.op)](_eval(node.left), _eval(node.right))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            func = _SAFE_FUNCS.get(node.func.id)
            if func is None or node.keywords:
                raise ValueError(f"Disallowed call: {node.func.id}")
            return func(*(_eval(arg) for arg in node.args))
        raise ValueError("Unsupported expression")

    try:
        tree = ast.parse(expr, mode="eval")
        result = _eval(tree)
        if isinstance(result, float) and result.is_integer():
            return int(result)
        if isinstance(result, float):
            return round(result, 6)
        return result
    except Exception:
        return n


class ScaleGen(inkex.EffectExtension):
    def add_arguments(self, pars):
        # Page 1 (Shape)
        pars.add_argument("-u", "--unit", type=str, default="mm", help="Unit")
        pars.add_argument(
            "-p",
            "--stype",
            type=str,
            default="circular",
            choices=("circular", "straight"),
            help="Type of scale to draw",
        )
        pars.add_argument(
            "--useref",
            type=inkex.Boolean,
            default=False,
            help="Reference is bounding box center",
        )
        pars.add_argument(
            "--insidetf",
            type=inkex.Boolean,
            default=False,
            help="Draw lines inside / below baseline",
        )
        pars.add_argument(
            "-b",
            "--external_length",
            type=float,
            default=100.0,
            help="Length of straight scale",
        )
        pars.add_argument(
            "--orientation",
            type=str,
            default="H",
            choices=("H", "V"),
            help="Major axis (H or V)",
        )
        pars.add_argument(
            "--radius", type=float, default=100.0, help="Circular scale radius"
        )
        pars.add_argument(
            "--originmark",
            type=inkex.Boolean,
            default=True,
            help="Mark circular origin with crosshair",
        )
        pars.add_argument(
            "--scaleradbegin", type=float, default=0.0, help="Radial start angle (deg)"
        )
        pars.add_argument(
            "--scaleradcount", type=float, default=90.0, help="Radial sweep angle (deg)"
        )

        # Page 2 (Labels)
        pars.add_argument(
            "--drawalllabels", type=inkex.Boolean, default=True, help="Draw labels"
        )
        pars.add_argument("-f", "--scalefrom", type=int, default=0, help="Number from")
        pars.add_argument("-t", "--scaleto", type=int, default=20, help="Number to")
        pars.add_argument(
            "--mathexpression", type=str, default="", help="Math expression using n"
        )
        pars.add_argument(
            "-c", "--reverse", type=inkex.Boolean, default=False, help="Reverse order"
        )
        pars.add_argument("-s", "--fontsize", type=float, default=10.0, help="Font size (pt)")
        pars.add_argument(
            "-i", "--suffix", type=str, default="", help="Text appended to label"
        )
        pars.add_argument(
            "--ishorizontal",
            type=inkex.Boolean,
            default=False,
            help="Keep circular labels horizontal",
        )
        pars.add_argument(
            "--fliplabel",
            type=inkex.Boolean,
            default=False,
            help="Flip label orientation 180 deg",
        )
        pars.add_argument(
            "-x", "--labeloffseth", type=float, default=0.0, help="Label offset in X"
        )
        pars.add_argument(
            "-y", "--labeloffsetv", type=float, default=0.0, help="Label offset in Y"
        )
        pars.add_argument(
            "--labeloffsetr", type=float, default=0.0, help="Radial label offset"
        )

        # Page 3 (Lines)
        pars.add_argument(
            "--perpline",
            type=inkex.Boolean,
            default=True,
            help="Draw perpendicular baseline / arc",
        )
        pars.add_argument(
            "--perplinestrokewidth",
            type=float,
            default=0.2,
            help="Perpendicular line stroke width",
        )
        pars.add_argument(
            "--perplineoffset", type=float, default=0.0, help="Perpendicular line offset"
        )
        pars.add_argument(
            "-g",
            "--labellinelength",
            type=float,
            default=10.0,
            help="Length of main label tick",
        )
        pars.add_argument(
            "--labellinestrokewidth",
            type=float,
            default=0.4,
            help="Stroke width of main label tick",
        )
        pars.add_argument(
            "-m", "--mark0", type=int, default=10, help="Draw every Nth label line"
        )
        pars.add_argument(
            "-w",
            "--mark1wid",
            type=float,
            default=75.0,
            help="Length of long lines (% of label line)",
        )
        pars.add_argument(
            "--longlinestrokewidth",
            type=float,
            default=0.2,
            help="Long lines stroke width",
        )
        pars.add_argument(
            "-n", "--mark1", type=int, default=5, help="Draw every Nth long line"
        )
        pars.add_argument(
            "-v",
            "--mark2wid",
            type=float,
            default=50.0,
            help="Length of short lines (% of label line)",
        )
        pars.add_argument(
            "--shortlinestrokewidth",
            type=float,
            default=0.2,
            help="Short line stroke width",
        )
        pars.add_argument(
            "-o", "--mark2", type=int, default=1, help="Draw every Nth short line"
        )

        # Dummy for Inkscape UI tabs
        pars.add_argument(
            "--tab", type=str, default="use", help="Selected UI tab"
        )

    def add_numeric_label(self, n, x, y, group, fontsize, rot_deg=0.0):
        """Draw a text label at (x, y) rotated by rot_deg degrees."""
        if not self.drawalllabels or group is None:
            return

        x = float(x)
        y = float(y)

        if self.scaletype == "straight":
            direction = -1.0 if self.insidetf else 1.0
            pad = fontsize * 0.8
            if self.orientation == "V":
                x += direction * pad + self.labeloffseth
                y -= self.labeloffsetv
            else:
                x += self.labeloffseth
                y += direction * pad - self.labeloffsetv

        if self.fliplabel:
            rot_deg += 180.0

        number = safe_eval_label_expr(self.mathexpression, n)
        text = etree.SubElement(group, inkex.addNS("text", "svg"))
        text.text = f"{number}{self.suffix}"

        style = {
            "text-align": "center",
            "text-anchor": "middle",
            "dominant-baseline": "central",
            "font-size": f"{fontsize}px",
            "font-family": "sans-serif",
            "fill": "#000000",
        }
        text.set("style", str(inkex.Style(style)))
        text.set("x", str(x))
        text.set("y", str(y))
        if rot_deg % 360.0 != 0.0:
            text.set("transform", f"rotate({rot_deg},{x},{y})")

    def add_straight_line(self, i, scalefrom, scaleto, group, grp_label, line_type=2):
        """Draw a tick or perpendicular baseline for a straight scale."""
        res = -self.res if self.orientation == "V" else self.res
        direction = -1.0 if self.insidetf else 1.0

        if self.reverse:
            n = scaleto - 1 - (i - scalefrom)
        else:
            n = i

        draw_label = False
        if line_type == 0:
            name = "label_line"
            stroke = self.labellinestrokewidth
            x1, y1 = 0.0, i * res
            x2, y2 = self.labellinelength * direction, i * res
            draw_label = True
        elif line_type == 1:
            name = "long_line"
            stroke = self.longlinestrokewidth
            x1, y1 = 0.0, i * res
            x2, y2 = self.labellinelength * self.mark1wid * direction, i * res
        elif line_type == 2:
            name = "short_line"
            stroke = self.shortlinestrokewidth
            x1, y1 = 0.0, i * res
            x2, y2 = self.labellinelength * self.mark2wid * direction, i * res
        elif line_type == 3:
            name = "perpendicular_line"
            stroke = self.perplinestrokewidth
            strokeoffset = self.labellinestrokewidth / 2.0
            x1 = self.perplineoffset * direction
            x2 = x1
            if self.orientation == "V":
                y1 = scalefrom * res + strokeoffset
                y2 = (scaleto - 1) * res - strokeoffset
            else:
                y1 = scalefrom * res - strokeoffset
                y2 = (scaleto - 1) * res + strokeoffset
        else:
            return

        line_style = {"stroke": "#000000", "stroke-width": str(stroke), "fill": "none"}

        if self.orientation == "H":
            x1, y1 = y1, x1
            x2, y2 = y2, x2

        if draw_label:
            self.add_numeric_label(n, x2, y2, grp_label, self.fontsize)

        line_attribs = {
            "style": str(inkex.Style(line_style)),
            inkex.addNS("label", "inkscape"): name,
            "d": f"M {x1},{y1} L {x2},{y2}",
        }
        etree.SubElement(group, inkex.addNS("path", "svg"), line_attribs)

    def add_radial_line(
        self, i, scalefrom, scaleto, group, grp_label, line_type=2, ishorizontal=True
    ):
        """Draw a radial tick or circular baseline arc."""
        if self.radius <= 0:
            return

        height = self.labellinelength
        count = scaleto - scalefrom
        countstatus = i - scalefrom
        n = (scaleto - 1 - countstatus) if self.reverse else i

        inc = self.radcount / (count - 1) if count > 1 else 0.0
        # 0 deg = 12 o'clock (top), increasing clockwise in SVG Y-down coords
        theta_deg = self.radbegin + countstatus * inc
        svg_angle_rad = math.radians(theta_deg - 90.0)
        cos_a = math.cos(svg_angle_rad)
        sin_a = math.sin(svg_angle_rad)

        # insidetf=False -> ticks point inward from radius; insidetf=True -> outward
        inside = -1.0 if self.insidetf else 1.0

        if line_type == 3:
            name = "perpendicular_line"
            stroke = self.perplinestrokewidth
            line_style = {
                "stroke": "#000000",
                "stroke-width": str(stroke),
                "fill": "none",
            }
            rx = self.radius - inside * self.perplineoffset
            if rx <= 0:
                return

            if abs(self.radcount) >= 360.0:
                circ_attribs = {
                    "style": str(inkex.Style(line_style)),
                    inkex.addNS("label", "inkscape"): name,
                    "cx": "0",
                    "cy": "0",
                    "r": str(rx),
                }
                etree.SubElement(group, inkex.addNS("circle", "svg"), circ_attribs)
                return

            strokeoffset = math.atan((self.labellinestrokewidth / 2.0) / self.radius)
            sweep = 1 if self.radcount >= 0 else 0
            sign = 1.0 if sweep else -1.0
            start = math.radians(self.radbegin - 90.0) - sign * strokeoffset
            end = math.radians(self.radbegin + self.radcount - 90.0) + sign * strokeoffset

            x1 = rx * math.cos(start)
            y1 = rx * math.sin(start)
            x2 = rx * math.cos(end)
            y2 = rx * math.sin(end)
            large_arc = 1 if abs(self.radcount) > 180.0 else 0

            line_attribs = {
                "style": str(inkex.Style(line_style)),
                inkex.addNS("label", "inkscape"): name,
                "d": f"M {x1},{y1} A {rx},{rx} 0 {large_arc},{sweep} {x2},{y2}",
                inkex.addNS("cx", "sodipodi"): "0",
                inkex.addNS("cy", "sodipodi"): "0",
                inkex.addNS("rx", "sodipodi"): str(rx),
                inkex.addNS("ry", "sodipodi"): str(rx),
                inkex.addNS("start", "sodipodi"): str(start if sweep else end),
                inkex.addNS("end", "sodipodi"): str(end if sweep else start),
                inkex.addNS("open", "sodipodi"): "true",
                inkex.addNS("type", "sodipodi"): "arc",
            }
            etree.SubElement(group, inkex.addNS("path", "svg"), line_attribs)
            return

        draw_label = False
        if line_type == 0:
            name = "label_line"
            stroke = self.labellinestrokewidth
            tick_len = height
            draw_label = True
        elif line_type == 1:
            name = "long_line"
            stroke = self.longlinestrokewidth
            tick_len = height * self.mark1wid
        elif line_type == 2:
            name = "short_line"
            stroke = self.shortlinestrokewidth
            tick_len = height * self.mark2wid
        else:
            return

        x1 = cos_a * self.radius
        y1 = sin_a * self.radius
        x2 = cos_a * (self.radius - inside * tick_len)
        y2 = sin_a * (self.radius - inside * tick_len)

        if draw_label:
            # Avoid overlapping first and last label on a full 360-degree scale
            is_last_360 = abs(self.radcount) == 360.0 and countstatus == count - 1
            if not is_last_360:
                label_r = (
                    self.radius
                    - inside * (height + self.fontsize * 0.9 + self.labeloffsetr)
                )
                x2label = cos_a * label_r + self.labeloffseth
                y2label = sin_a * label_r - self.labeloffsetv
                rot_deg = 0.0 if ishorizontal else theta_deg
                self.add_numeric_label(
                    n, x2label, y2label, grp_label, self.fontsize, rot_deg
                )

        line_style = {"stroke": "#000000", "stroke-width": str(stroke), "fill": "none"}
        line_attribs = {
            "style": str(inkex.Style(line_style)),
            inkex.addNS("label", "inkscape"): name,
            "d": f"M {x1},{y1} L {x2},{y2}",
        }
        etree.SubElement(group, inkex.addNS("path", "svg"), line_attribs)

    def skipfunc(self, i, mark_array, groups):
        """Determine tick type (0=label, 1=long, 2=short) for index i."""
        if mark_array[0] != 0 and (i % mark_array[0]) == 0:
            return False, groups[0], 0
        if mark_array[1] != 0 and (i % mark_array[1]) == 0:
            return False, groups[1], 1
        if mark_array[2] != 0 and (i % mark_array[2]) == 0:
            return False, groups[2], 2
        return True, groups[0], 0

    def _get_canvas_center(self):
        try:
            centre = self.svg.namedview.center
            cx, cy = float(centre[0]), float(centre[1])
            if cx != 0.0 or cy != 0.0:
                return cx, cy
        except Exception:
            pass
        return self.svg.viewbox_width / 2.0, self.svg.viewbox_height / 2.0

    def effect(self):
        self.unit = self.options.unit
        self.scaletype = self.options.stype
        self.useref = self.options.useref
        self.insidetf = self.options.insidetf

        self.external_length = self.svg.unittouu(
            f"{self.options.external_length}{self.unit}"
        )
        self.orientation = self.options.orientation
        self.radius = self.svg.unittouu(f"{self.options.radius}{self.unit}")
        self.originmark = self.options.originmark
        self.radbegin = self.options.scaleradbegin
        self.radcount = self.options.scaleradcount

        self.drawalllabels = self.options.drawalllabels
        self.scalefrom = self.options.scalefrom
        self.scaleto = self.options.scaleto
        self.mathexpression = self.options.mathexpression
        self.reverse = self.options.reverse

        self.fontsize = self.svg.unittouu(f"{self.options.fontsize}pt")
        self.suffix = self.options.suffix
        self.ishorizontal = self.options.ishorizontal
        self.fliplabel = self.options.fliplabel
        self.labeloffseth = self.svg.unittouu(f"{self.options.labeloffseth}{self.unit}")
        self.labeloffsetv = self.svg.unittouu(f"{self.options.labeloffsetv}{self.unit}")
        self.labeloffsetr = self.svg.unittouu(f"{self.options.labeloffsetr}{self.unit}")

        self.perpline = self.options.perpline
        self.perplinestrokewidth = self.svg.unittouu(
            f"{self.options.perplinestrokewidth}{self.unit}"
        )
        self.perplineoffset = self.svg.unittouu(
            f"{self.options.perplineoffset}{self.unit}"
        )

        self.labellinelength = self.svg.unittouu(
            f"{self.options.labellinelength}{self.unit}"
        )
        self.labellinestrokewidth = self.svg.unittouu(
            f"{self.options.labellinestrokewidth}{self.unit}"
        )
        self.mark0 = self.options.mark0

        self.mark1wid = self.options.mark1wid / 100.0
        self.longlinestrokewidth = self.svg.unittouu(
            f"{self.options.longlinestrokewidth}{self.unit}"
        )
        self.mark1 = self.options.mark1

        self.mark2wid = self.options.mark2wid / 100.0
        self.shortlinestrokewidth = self.svg.unittouu(
            f"{self.options.shortlinestrokewidth}{self.unit}"
        )
        self.mark2 = self.options.mark2

        mark_array = [self.mark0, self.mark1, self.mark2]

        # Allow positive-to-negative or negative-to-positive ranges
        if self.scalefrom <= self.scaleto:
            self.scaleto += 1
        else:
            self.scaleto, self.scalefrom = self.scalefrom + 1, self.scaleto

        num_ticks = self.scaleto - self.scalefrom
        self.res = (
            self.external_length / (num_ticks - 1) if num_ticks > 1 else 0.0
        )

        # Determine center of placement
        cx, cy = self._get_canvas_center()
        if self.useref:
            centers = [
                (node.bounding_box().center.x, node.bounding_box().center.y)
                for node in self.svg.selected.values()
                if node.bounding_box() is not None
            ]
            if centers:
                cx = sum(c[0] for c in centers) / len(centers)
                cy = sum(c[1] for c in centers) / len(centers)

        if self.scaletype == "straight":
            midpoint = (self.scalefrom + self.scaleto - 1) * self.res / 2.0
            if self.orientation == "V":
                cy += midpoint
            else:
                cx -= midpoint

        grp_attribs = {
            inkex.addNS("label", "inkscape"): "Instrument_scale",
            "transform": f"translate({cx},{cy})",
        }
        toplevel_group = etree.SubElement(
            self.svg.get_current_layer(), inkex.addNS("g", "svg"), grp_attribs
        )

        groups = [None, None, None, None]
        groups[0] = etree.SubElement(
            toplevel_group,
            inkex.addNS("g", "svg"),
            {inkex.addNS("label", "inkscape"): "Label_line"},
        )
        if self.mark1 > 0:
            groups[1] = etree.SubElement(
                toplevel_group,
                inkex.addNS("g", "svg"),
                {inkex.addNS("label", "inkscape"): "Long_line"},
            )
        if self.mark2 > 0:
            groups[2] = etree.SubElement(
                toplevel_group,
                inkex.addNS("g", "svg"),
                {inkex.addNS("label", "inkscape"): "Short_line"},
            )
        if self.drawalllabels:
            groups[3] = etree.SubElement(
                toplevel_group,
                inkex.addNS("g", "svg"),
                {inkex.addNS("label", "inkscape"): "Labels"},
            )

        if self.scaletype == "straight":
            for i in range(self.scalefrom, self.scaleto):
                skip, group, line_type = self.skipfunc(i, mark_array, groups)
                if not skip and group is not None:
                    self.add_straight_line(
                        i, self.scalefrom, self.scaleto, group, groups[3], line_type
                    )
            if self.perpline:
                self.add_straight_line(
                    0, self.scalefrom, self.scaleto, toplevel_group, groups[3], 3
                )

        elif self.scaletype == "circular":
            for i in range(self.scalefrom, self.scaleto):
                skip, group, line_type = self.skipfunc(i, mark_array, groups)
                if not skip and group is not None:
                    self.add_radial_line(
                        i,
                        self.scalefrom,
                        self.scaleto,
                        group,
                        groups[3],
                        line_type,
                        self.ishorizontal,
                    )
            if self.perpline:
                self.add_radial_line(
                    0,
                    self.scalefrom,
                    self.scaleto,
                    toplevel_group,
                    groups[3],
                    3,
                    self.ishorizontal,
                )
            if self.originmark:
                grp_origin = etree.SubElement(
                    toplevel_group,
                    inkex.addNS("g", "svg"),
                    {inkex.addNS("label", "inkscape"): "Radial_center"},
                )
                origin_len = self.labellinelength * self.mark2wid / 2.0
                line_style = {
                    "stroke": "#000000",
                    "stroke-width": str(self.shortlinestrokewidth),
                    "fill": "none",
                }
                for idx, d in enumerate(
                    (
                        f"M {origin_len},{origin_len} L {-origin_len},{-origin_len}",
                        f"M {-origin_len},{origin_len} L {origin_len},{-origin_len}",
                    ),
                    start=1,
                ):
                    etree.SubElement(
                        grp_origin,
                        inkex.addNS("path", "svg"),
                        {
                            "style": str(inkex.Style(line_style)),
                            inkex.addNS("label", "inkscape"): f"origin_mark_{idx}",
                            "d": d,
                        },
                    )


if __name__ == "__main__":
    ScaleGen().run()
