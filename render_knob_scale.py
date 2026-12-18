#! /usr/bin/python
'''
Copyright (C) 2017 Artem Synytsyn a.synytsyn@gmail.com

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
Foundation, Inc., 51 Franklin Street, Fifth Floor, Boston, MA  02110-1301, USA.
'''

from math import cos, log, pi, radians, sin

import inkex
from lxml import etree


class Knob_Scale(inkex.EffectExtension):
    def add_arguments(self, pars):
        # General settings
        pars.add_argument("--x", type=float, default=0.0, help="Center X")
        pars.add_argument("--y", type=float, default=0.0, help="Center Y")
        pars.add_argument("--radius", type=float, default=100.0, help="Knob radius")
        pars.add_argument("--linewidth", type=float, default=1.0, help="Line width")
        pars.add_argument(
            "--angle",
            type=float,
            default=260.0,
            help="Angle of the knob scale in degrees",
        )
        pars.add_argument(
            "--draw_arc", type=inkex.Boolean, default=True, help="Draw scale arc"
        )
        pars.add_argument(
            "--draw_centering_circle",
            type=inkex.Boolean,
            default=False,
            help="Draw outer centering circle",
        )
        pars.add_argument(
            "-u",
            "--units",
            type=str,
            default="px",
            help="Units to measure size of knob",
        )

        # Tick settings
        pars.add_argument("--n_ticks", type=int, default=5, help="Number of main ticks")
        pars.add_argument("--ticksize", type=float, default=10.0, help="Main tick size")
        pars.add_argument(
            "--n_subticks",
            type=int,
            default=10,
            help="Number of subticks between main ticks",
        )
        pars.add_argument(
            "--subticksize", type=float, default=5.0, help="Subtick size"
        )
        pars.add_argument(
            "--style",
            type=str,
            default="marks_outwards",
            choices=("marks_outwards", "marks_inwards", "marks_circles"),
            help="Style of marks",
        )
        pars.add_argument(
            "--logarithmic_ticks",
            type=inkex.Boolean,
            default=False,
            help="Whether to space ticks according to a log scale.",
        )
        pars.add_argument(
            "--logarithmic_subticks",
            type=inkex.Boolean,
            default=False,
            help="Whether to space subticks according to a log scale. "
            "Using this without the log-scale ticks will make "
            "an exponential scale.",
        )

        # Label settings
        pars.add_argument(
            "--labels_enabled",
            type=inkex.Boolean,
            default=False,
            help="Enable numeric labels on main ticks",
        )
        pars.add_argument(
            "--rounding_level",
            type=int,
            default=0,
            help="Decimal places for labels (0 for integers)",
        )
        pars.add_argument("--text_size", type=float, default=10.0, help="Label font size")
        pars.add_argument(
            "--text_offset", type=float, default=20.0, help="Label offset from ticks"
        )
        pars.add_argument(
            "--start_value", type=float, default=0.0, help="Start label value"
        )
        pars.add_argument(
            "--stop_value", type=float, default=10.0, help="Stop label value"
        )

        # Dummy argument used by Inkscape notebook tabs
        pars.add_argument("--tab", type=str, default="")

    def draw_text(self, textvalue, radius, angular_position, text_size, parent):
        text = etree.Element(inkex.addNS("text", "svg"))
        text.text = textvalue

        text.set("x", str(self.x_offset + radius * cos(angular_position)))
        text.set("y", str(self.y_offset + radius * sin(angular_position)))

        style = {
            "text-align": "center",
            "text-anchor": "middle",
            "dominant-baseline": "central",
            "font-size": f"{text_size}px",
            "font-family": "sans-serif",
            "fill": "#000000",
        }
        text.set("style", str(inkex.Style(style)))
        parent.append(text)

    def draw_knob_arc(self, radius, parent, angle, transform=""):
        if angle <= 0 or radius <= 0:
            return

        style = {
            "stroke": "#000000",
            "stroke-width": str(self.linewidth),
            "fill": "none",
        }

        if angle >= 2 * pi:
            circ_attribs = {
                "style": str(inkex.Style(style)),
                "cx": str(self.x_offset),
                "cy": str(self.y_offset),
                "r": str(radius),
            }
            if transform:
                circ_attribs["transform"] = transform
            etree.SubElement(parent, inkex.addNS("circle", "svg"), circ_attribs)
            return

        start_angle = 1.5 * pi - 0.5 * angle
        end_angle = 1.5 * pi + 0.5 * angle

        x1 = self.x_offset + radius * cos(start_angle)
        y1 = self.y_offset + radius * sin(start_angle)
        x2 = self.x_offset + radius * cos(end_angle)
        y2 = self.y_offset + radius * sin(end_angle)
        large_arc = 1 if angle > pi else 0

        ell_attribs = {
            "style": str(inkex.Style(style)),
            "d": f"M {x1},{y1} A {radius},{radius} 0 {large_arc},1 {x2},{y2}",
            inkex.addNS("cx", "sodipodi"): str(self.x_offset),
            inkex.addNS("cy", "sodipodi"): str(self.y_offset),
            inkex.addNS("rx", "sodipodi"): str(radius),
            inkex.addNS("ry", "sodipodi"): str(radius),
            inkex.addNS("start", "sodipodi"): str(start_angle),
            inkex.addNS("end", "sodipodi"): str(end_angle),
            inkex.addNS("open", "sodipodi"): "true",
            inkex.addNS("type", "sodipodi"): "arc",
        }
        if transform:
            ell_attribs["transform"] = transform

        etree.SubElement(parent, inkex.addNS("path", "svg"), ell_attribs)

    def draw_centering_circle(self, radius, parent):
        if radius <= 0:
            return

        style = {
            "stroke": "#000000",
            "stroke-width": str(self.linewidth),
            "fill": "none",
        }
        circ_attribs = {
            "style": str(inkex.Style(style)),
            "cx": str(self.x_offset),
            "cy": str(self.y_offset),
            "r": str(radius),
        }
        etree.SubElement(parent, inkex.addNS("circle", "svg"), circ_attribs)

    def draw_circle_mark(self, x_offset, y_offset, radius, mark_angle, mark_length, parent):
        cx = x_offset + radius * cos(mark_angle)
        cy = y_offset + radius * sin(mark_angle)
        r = mark_length / 2.0

        style = {
            "stroke": "#000000",
            "stroke-width": "0",
            "fill": "#000000",
        }
        circ_attribs = {
            "style": str(inkex.Style(style)),
            "cx": str(cx),
            "cy": str(cy),
            "r": str(r),
        }
        etree.SubElement(parent, inkex.addNS("circle", "svg"), circ_attribs)

    def draw_knob_line_mark(self, x_offset, y_offset, radius, mark_angle, mark_length, parent):
        x1 = x_offset + radius * cos(mark_angle)
        y1 = y_offset + radius * sin(mark_angle)
        x2 = x_offset + (radius + mark_length) * cos(mark_angle)
        y2 = y_offset + (radius + mark_length) * sin(mark_angle)

        line_style = {
            "stroke": "#000000",
            "stroke-width": str(self.linewidth),
            "fill": "none",
        }
        line_attribs = {
            "style": str(inkex.Style(line_style)),
            "d": f"M {x1},{y1} L {x2},{y2}",
        }
        etree.SubElement(parent, inkex.addNS("path", "svg"), line_attribs)

    def draw_tick(self, radius, mark_angle, mark_size, parent):
        if self.options.style in ("marks_inwards", "marks_outwards"):
            self.draw_knob_line_mark(
                self.x_offset, self.y_offset, radius, mark_angle, mark_size, parent
            )
        elif self.options.style == "marks_circles":
            self.draw_circle_mark(
                self.x_offset, self.y_offset, radius, mark_angle, mark_size, parent
            )

    def get_tick_angles(self):
        n_ticks = self.options.n_ticks
        if n_ticks <= 0:
            return []
        if n_ticks == 1:
            return [1.5 * pi]

        angle = radians(self.options.angle)
        start_angle = 1.5 * pi - 0.5 * angle

        if self.options.logarithmic_ticks:
            return [
                start_angle + angle * log(i + 1) / log(n_ticks)
                for i in range(n_ticks)
            ]

        ticks_delta = angle / (n_ticks - 1)
        return [start_angle + ticks_delta * i for i in range(n_ticks)]

    def get_tick_labels(self):
        start_num = self.options.start_value
        end_num = self.options.stop_value
        n_ticks = self.options.n_ticks
        if n_ticks <= 0:
            return []

        rounding_level = self.options.rounding_level
        if rounding_level <= 0:
            rounding_level = None

        if n_ticks == 1:
            return [str(round(start_num, rounding_level))]

        labels = []
        label_delta = (end_num - start_num) / (n_ticks - 1)
        for tick in range(n_ticks):
            num = start_num + tick * label_delta
            labels.append(str(round(num, rounding_level)))
        return labels

    def get_subtick_angles(self, tick_angles=None):
        n_ticks = self.options.n_ticks
        n_subticks = self.options.n_subticks
        if n_ticks < 2 or n_subticks <= 0:
            return []

        angle = radians(self.options.angle)
        start_angle = 1.5 * pi - 0.5 * angle

        subtick_angles = []
        if tick_angles is None:
            tick_angles = self.get_tick_angles()

        for tick, cur_tick_angle in enumerate(tick_angles[:-1]):
            next_tick_angle = tick_angles[tick + 1]
            tick_delta = next_tick_angle - cur_tick_angle
            if self.options.logarithmic_ticks:
                for i in range(n_subticks):
                    fraction = (i + 1) / (n_subticks + 1) + tick
                    fraction = log(fraction + 1) / log(n_ticks)
                    subtick_angles.append(start_angle + angle * fraction)
            elif self.options.logarithmic_subticks:
                for i in range(n_subticks):
                    fraction = log(i + 2) / log(n_subticks + 2)
                    subtick_angles.append(cur_tick_angle + tick_delta * fraction)
            else:  # linear
                for i in range(n_subticks):
                    fraction = (i + 1) / (n_subticks + 1)
                    subtick_angles.append(cur_tick_angle + tick_delta * fraction)
        return subtick_angles

    def effect(self):
        layer = self.svg.get_current_layer()
        parent = etree.SubElement(
            layer,
            inkex.addNS("g", "svg"),
            {inkex.addNS("label", "inkscape"): "Knob Scale"},
        )

        units = self.options.units
        radius = self.svg.unittouu(f"{self.options.radius}{units}")
        self.x_offset = self.svg.unittouu(f"{self.options.x}{units}")
        self.y_offset = self.svg.unittouu(f"{self.options.y}{units}")
        self.linewidth = self.svg.unittouu(f"{self.options.linewidth}{units}")

        sweep_angle = radians(self.options.angle)
        is_outer = self.options.style != "marks_inwards"

        tick_length = self.svg.unittouu(f"{self.options.ticksize}{units}")
        subtick_length = self.svg.unittouu(f"{self.options.subticksize}{units}")

        # Labeling settings
        text_spacing = self.svg.unittouu(f"{self.options.text_offset}{units}")
        text_size = self.svg.unittouu(f"{self.options.text_size}{units}")

        if not is_outer:
            subtick_radius = radius + tick_length - subtick_length
            arc_radius = radius + tick_length
        else:
            subtick_radius = radius
            arc_radius = radius

        if self.options.draw_arc:
            self.draw_knob_arc(arc_radius, parent, sweep_angle)

        if self.options.draw_centering_circle:
            self.draw_centering_circle(
                arc_radius + tick_length + text_size + text_spacing, parent
            )

        # Draw main ticks
        tick_angles = self.get_tick_angles()
        for tick_angle in tick_angles:
            self.draw_tick(radius, tick_angle, tick_length, parent)

        # Draw subticks
        for subtick_angle in self.get_subtick_angles(tick_angles):
            self.draw_tick(subtick_radius, subtick_angle, subtick_length, parent)

        if self.options.labels_enabled:
            labels = self.get_tick_labels()
            label_radius = radius + tick_length + text_spacing
            for tick_angle, label in zip(tick_angles, labels):
                self.draw_text(label, label_radius, tick_angle, text_size, parent)


if __name__ == "__main__":
    Knob_Scale().run()
