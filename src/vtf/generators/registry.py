"""Generator library. Agents register new generators here once their contract tests pass.

Each generator class carries a `meta` card (domain, description, tags, status, requires,
contract_test). See vtf.generators.library for listing, scaffolding, verifying and bulk building.
"""
from vtf.generators.chart_bar.generator import (ChartBarGenerator, ChartLineGenerator,
                                                ChartScatterGenerator)
from vtf.generators.clock.generator import ClockGenerator
from vtf.generators.cylinder.generator import CylinderGenerator
from vtf.generators.dialmeter.generator import DialMeterGenerator
from vtf.generators.gauge.generator import GaugeGenerator
from vtf.generators.gauge3d.generator import Gauge3DGenerator
from vtf.generators.logbar.generator import LogBarGenerator
from vtf.generators.med_dosing.generator import MedDosingGenerator
from vtf.generators.linchart.wave2 import (ChartGroupedBarGenerator, ChartPieGenerator,
                                          ChartStackedBarGenerator)
from vtf.generators.panel.generator import PanelGenerator
from vtf.generators.thermometer.generator import ThermometerGenerator

REGISTRY = {
    # meter reading
    "analog_gauge": GaugeGenerator, "gauge_panel": PanelGenerator, "gauge_3d": Gauge3DGenerator,
    "analog_clock": ClockGenerator, "dial_meter": DialMeterGenerator,
    "thermometer": ThermometerGenerator, "measuring_cylinder": CylinderGenerator,
    "med_dosing": MedDosingGenerator,
    # charts
    "log_bar_chart": LogBarGenerator,
    "chart_bar": ChartBarGenerator, "chart_line": ChartLineGenerator,
    "chart_scatter": ChartScatterGenerator, "chart_grouped_bar": ChartGroupedBarGenerator,
    "chart_stacked_bar": ChartStackedBarGenerator, "chart_pie": ChartPieGenerator,
}


def get_generator(name: str):
    return REGISTRY[name]()
