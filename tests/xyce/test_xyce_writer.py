"""Unit tests for the Xyce netlist writer (no simulator binary needed).

Assertions are substring/regex based on purpose: PADE encodes parameter
values into generated subckt names, so full-file goldens would be brittle.
"""

import re

from pade.backends.xyce.netlist_writer import XyceNetlistWriter
from pade.core.testbench import Testbench
from pade.statement import Analysis, IC, Include, Options, Save, Statement
from pade.stdlib import B, C, R, V


class RCLowpassTB(Testbench):
    def __init__(self):
        super().__init__('tb_rc_xyce')
        self.add_cell(V, 'V1', dc=0.5, ac=1.0)
        self.V1.connect(['p', 'n'], ['in', '0'])
        self.add_cell(R, 'R1', r=1e3)
        self.R1.connect(['p', 'n'], ['in', 'out'])
        self.add_cell(C, 'C1', c=1e-9)
        self.C1.connect(['p', 'n'], ['out', '0'])


def netlist(statements):
    return XyceNetlistWriter().generate_netlist(RCLowpassTB(), statements)


def test_no_ngspice_ascii_option():
    text = netlist([Analysis('tran', stop=1e-6)])
    assert '.options filetype=ascii' not in text
    assert text.rstrip().endswith('.end')


def test_instances_and_sources():
    text = netlist([Analysis('op')])
    assert re.search(r'^R1 in out 1k$', text, re.M)
    assert re.search(r'^C1 out 0 1n$', text, re.M)
    assert re.search(r'^V1 in 0 dc 500m ac 1$', text, re.M)


def test_analyses():
    text = netlist([
        Analysis('tran', stop=1e-6, step=1e-9),
        Analysis('ac', variation='dec', points=10, start=1, stop=1e9),
        Analysis('dc', src='V1', start=0, stop=1, step=0.01),
        Analysis('op'),
    ])
    assert re.search(r'^\.tran 1n 1u$', text, re.M)
    assert re.search(r'^\.ac dec 10 1 1g$', text, re.M)
    assert re.search(r'^\.dc V1 0 1 10m$', text, re.M)
    assert re.search(r'^\.op$', text, re.M)


def test_save_becomes_comment():
    text = netlist([Analysis('tran', stop=1e-6), Save(['out', 'in'])])
    assert '.save' not in text
    assert re.search(r'^\* save: handled by the -r rawfile', text, re.M)


def test_options_classified_into_packages():
    text = netlist([Analysis('op'), Options(reltol=1e-4, temp=27)])
    assert re.search(r'^\.options timeint reltol=', text, re.M)
    assert re.search(r'^\.options device temp=27$', text, re.M)


def test_options_explicit_package_passthrough():
    text = netlist([Analysis('op'), Options('timeint', method='gear')])
    assert re.search(r'^\.options timeint method=gear$', text, re.M)


def test_options_unknown_key_dropped():
    text = netlist([Analysis('op'), Options(noexistoption=42)])
    assert 'noexistoption' not in text


def test_include_with_section_becomes_lib():
    text = netlist([
        Analysis('op'),
        Include('/models/lib.spice', selector='section=tt'),
        Include('/models/plain.spice'),
    ])
    assert re.search(r'^\.lib "/models/lib\.spice" tt$', text, re.M)
    assert re.search(r'^\.include "/models/plain\.spice"$', text, re.M)


def test_ic():
    text = netlist([Analysis('tran', stop=1e-6), IC(out=0.25)])
    assert re.search(r'^\.ic v\(out\)=250m$', text, re.M)


def test_bsource_expression_braced():
    tb = RCLowpassTB()
    tb.add_cell(B, 'B1', expr='V(in)*2', type='V')
    tb.B1.connect(['p', 'n'], ['bout', '0'])
    text = XyceNetlistWriter().generate_netlist(tb, [Analysis('op')])
    assert re.search(r'^B1 bout 0 V=\{V\(in\)\*2\}$', text, re.M)


def test_raw_statement_passthrough():
    text = netlist([Analysis('op'), Statement('.temp 85')])
    assert re.search(r'^\.temp 85$', text, re.M)
