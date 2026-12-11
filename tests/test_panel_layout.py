"""Huecos de carril DIN y asignación de cargas a canales (PLAN.md M5)."""

import pytest
from django.core.exceptions import ValidationError

from apps.panel.models import ChannelAssignment
from apps.panel.services import assignment as svc
from apps.panel.services import layout

from .factories import CatalogDeviceFactory, place

# ---------------------------------------------------------------------------
# Carriles y huecos
# ---------------------------------------------------------------------------


def test_create_panel_has_numbered_rails(panel):
    assert panel.code == "CG"
    assert [(r.order, r.capacity_modules) for r in panel.rails.all()] == [(1, 18), (2, 18)]


def test_first_fit_fills_left_to_right_and_codes_by_type(rail, din_catalog):
    q1 = layout.place_module(rail, din_catalog["mcb"])
    id1 = layout.place_module(rail, din_catalog["rcd"])
    ka1 = layout.place_module(rail, din_catalog["sw16"])
    assert [(m.code, m.position) for m in (q1, id1, ka1)] == [("Q1", 0), ("ID1", 2), ("KA1", 4)]
    assert layout.free_gaps(rail) == [(12, 6)]


def test_overlap_is_rejected(rail, din_catalog):
    layout.place_module(rail, din_catalog["sw8"], position=4)  # ocupa 4..7
    with pytest.raises(ValidationError, match="solapa"):
        layout.place_module(rail, din_catalog["mcb"], position=6)
    with pytest.raises(ValidationError, match="solapa"):
        layout.place_module(rail, din_catalog["sw8"], position=2)
    layout.place_module(rail, din_catalog["mcb"], position=2)  # justo al lado: cabe


def test_rail_overflow_is_rejected(rail, din_catalog):
    with pytest.raises(ValidationError, match="No cabe"):
        layout.place_module(rail, din_catalog["sw16"], position=12)  # 12 + 8 > 18
    layout.place_module(rail, din_catalog["sw16"], position=10)  # 10 + 8 = 18: cabe exacto


def test_full_rail_reports_no_gap(rail, din_catalog):
    layout.place_module(rail, din_catalog["sw16"])
    layout.place_module(rail, din_catalog["sw16"])
    with pytest.raises(ValidationError, match="No hay 4U libres"):
        layout.place_module(rail, din_catalog["sw8"])
    layout.place_module(rail, din_catalog["mcb"])  # quedan 2U


def test_first_fit_uses_inner_gap(rail, din_catalog):
    layout.place_module(rail, din_catalog["mcb"], position=0)
    layout.place_module(rail, din_catalog["mcb"], position=6)
    assert layout.free_gaps(rail) == [(2, 4), (8, 10)]
    assert layout.place_module(rail, din_catalog["sw8"]).position == 2
    assert layout.place_module(rail, din_catalog["sw16"]).position == 8


def test_only_din_devices_go_on_rail(rail, catalog):
    with pytest.raises(ValidationError, match="no va en el cuadro"):
        layout.place_module(rail, catalog["light"])


def test_move_within_and_between_rails(panel, din_catalog):
    rail1, rail2 = panel.rails.all()
    module = layout.place_module(rail1, din_catalog["sw8"])
    other = layout.place_module(rail1, din_catalog["mcb"], position=6)  # ocupa 6..7
    layout.move_module(module, rail1, 2)  # se solapa con su propia posición anterior: permitido
    assert module.position == 2
    with pytest.raises(ValidationError, match="solapa"):
        layout.move_module(module, rail1, 3)
    layout.move_module(other, rail2, 16)
    assert (other.rail, other.position) == (rail2, 16)


def test_duplicate_code_in_panel_is_rejected(panel, din_catalog):
    rail1, rail2 = panel.rails.all()
    layout.place_module(rail1, din_catalog["mcb"], code="Q7")
    with pytest.raises(ValidationError, match="Q7"):
        layout.place_module(rail2, din_catalog["mcb"], code="Q7")


def test_cannot_shrink_rail_below_used(rail, din_catalog):
    layout.place_module(rail, din_catalog["sw8"], position=12)  # hasta 16
    with pytest.raises(ValidationError, match="16"):
        layout.resize_rail(rail, 12)
    assert layout.resize_rail(rail, 24).capacity_modules == 24


def test_delete_rail_renumbers(panel):
    layout.add_rail(panel, 24)
    layout.delete_rail(panel.rails.get(order=1))
    assert [(r.order, r.capacity_modules) for r in panel.rails.all()] == [(1, 18), (2, 24)]


def test_upstream_rejects_cycles(rail, din_catalog):
    rcd = layout.place_module(rail, din_catalog["rcd"])
    mcb = layout.place_module(rail, din_catalog["mcb"])
    layout.set_upstream(mcb, rcd).save()
    with pytest.raises(ValidationError, match="ciclo"):
        layout.set_upstream(rcd, mcb)


# ---------------------------------------------------------------------------
# Asignación de canales
# ---------------------------------------------------------------------------


@pytest.fixture
def blinds(floor, room, catalog):
    return [place(floor, catalog["blind"], room) for _ in range(3)]


def test_assign_uses_first_free_channel_and_empties_pending(floor, rail, din_catalog, lights):
    actuator = layout.place_module(rail, din_catalog["sw8"])
    assert list(svc.unassigned_loads(floor.project)) == lights
    a1 = svc.assign(lights[0], actuator)
    a2 = svc.assign(lights[1], actuator, channel=3)
    a3 = svc.assign(lights[2], actuator)
    assert [(a.channel, a.channel_label) for a in (a1, a2, a3)] == [(1, "A"), (3, "C"), (2, "B")]
    assert svc.free_channels(actuator) == [4, 5, 6, 7, 8]
    for light in lights[3:]:
        svc.assign(light, actuator)
    assert list(svc.unassigned_loads(floor.project)) == []


def test_duplicate_channel_is_rejected(rail, din_catalog, lights):
    actuator = layout.place_module(rail, din_catalog["sw8"])
    svc.assign(lights[0], actuator, channel=2)
    with pytest.raises(ValidationError, match="canal B .* ya lo usa L-SAL-01"):
        svc.assign(lights[1], actuator, channel=2)


def test_channel_out_of_range(rail, din_catalog, lights):
    actuator = layout.place_module(rail, din_catalog["dim4"])
    dimmer = lights[0]
    dimmer.catalog_device = CatalogDeviceFactory(dimmable=True)
    with pytest.raises(ValidationError, match="4 canales"):
        svc.assign(dimmer, actuator, channel=5)


def test_full_actuator_has_no_free_channel(rail, din_catalog, floor, room, catalog):
    actuator = layout.place_module(rail, din_catalog["dim4"])
    dimmers = [place(floor, catalog["dimmer"], room) for _ in range(5)]
    for d in dimmers[:4]:
        svc.assign(d, actuator)
    with pytest.raises(ValidationError, match="no tiene canales libres"):
        svc.assign(dimmers[4], actuator)


def test_reassign_moves_load_and_frees_old_channel(panel, din_catalog, lights):
    rail1, rail2 = panel.rails.all()
    ka1 = layout.place_module(rail1, din_catalog["sw8"])
    ka2 = layout.place_module(rail2, din_catalog["sw16"])
    svc.assign(lights[0], ka1, channel=1)
    svc.assign(lights[0], ka2, channel=5)
    assert ChannelAssignment.objects.count() == 1
    assert 1 in svc.free_channels(ka1)
    assert 5 not in svc.free_channels(ka2)
    svc.assign(lights[0], ka2, channel=5)  # reasignar al mismo canal no choca consigo misma


@pytest.mark.parametrize(
    ("load_key", "actuator_key", "ok"),
    [
        ("light", "sw8", True),
        ("light", "multi8", True),
        ("light", "dim4", False),
        ("light", "shutter4", False),
        ("dimmer", "dim4", True),
        ("dimmer", "sw8", False),
        ("blind", "shutter4", True),
        ("blind", "multi8", True),
        ("blind", "sw8", False),
    ],
)
def test_actuator_compatibility(floor, room, catalog, rail, din_catalog, load_key, actuator_key, ok):
    load = place(floor, catalog[load_key], room)
    actuator = layout.place_module(rail, din_catalog[actuator_key])
    if ok:
        svc.assign(load, actuator)
    else:
        with pytest.raises(ValidationError, match="no sirve"):
            svc.assign(load, actuator)


def test_blind_with_span_two_takes_channel_pairs(rail, din_catalog, blinds, lights):
    """Actuador multifunción: cada persiana ocupa un par fijo de salidas (A+B, C+D…)."""
    multi = layout.place_module(rail, din_catalog["multi8"])
    assert svc.assign(blinds[0], multi).channel == 1  # A+B
    assert svc.free_channels(multi, span=2) == [3, 5, 7]
    assert svc.assign(lights[0], multi).channel == 3  # luz en C: rompe el par C+D
    assert svc.free_channels(multi, span=2) == [5, 7]
    assert svc.assign(blinds[1], multi).channel == 5  # E+F
    with pytest.raises(ValidationError, match="canal B .* ya lo usa"):
        svc.assign(lights[1], multi, channel=2)  # B reservado por la primera persiana
    with pytest.raises(ValidationError, match="impar"):
        svc.assign(blinds[2], multi, channel=4)
    assert svc.channel_map(multi)[2].primary is False


def test_blind_on_shutter_actuator_uses_one_channel(rail, din_catalog, blinds):
    shutter = layout.place_module(rail, din_catalog["shutter4"])
    assert [svc.assign(b, shutter).channel for b in blinds] == [1, 2, 3]


def test_protection_must_be_mcb(rail, din_catalog, lights):
    actuator = layout.place_module(rail, din_catalog["sw8"])
    mcb = layout.place_module(rail, din_catalog["mcb"])
    rcd = layout.place_module(rail, din_catalog["rcd"])
    a = svc.assign(lights[0], actuator, protection=mcb)
    assert a.protection == mcb
    with pytest.raises(ValidationError, match="magnetotérmico"):
        svc.set_protection(a, rcd)
    with pytest.raises(ValidationError, match="magnetotérmico"):
        svc.assign(lights[1], actuator, protection=actuator)


def test_cannot_assign_switch_or_foreign_actuator(floor, switch, rail, din_catalog, lights):
    from .factories import FloorFactory

    actuator = layout.place_module(rail, din_catalog["sw8"])
    with pytest.raises(ValidationError, match="no es una carga"):
        svc.assign(switch, actuator)
    other_panel = layout.create_panel(FloorFactory().project, rails=1)
    foreign = layout.place_module(other_panel.rails.first(), din_catalog["sw8"])
    with pytest.raises(ValidationError, match="otro proyecto"):
        svc.assign(lights[0], foreign)


def test_deleting_actuator_returns_loads_to_pending(floor, rail, din_catalog, lights):
    actuator = layout.place_module(rail, din_catalog["sw8"])
    svc.assign(lights[0], actuator)
    actuator.delete()
    assert lights[0] in svc.unassigned_loads(floor.project)
