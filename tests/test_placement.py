from apps.design.models import SwitchButton

from .factories import RoomFactory, place


def test_switch_gets_one_button_per_key(switch):
    assert list(switch.buttons.values_list("index", flat=True)) == [1, 2, 3, 4, 5, 6]


def test_codes_follow_plan_convention(floor, room, catalog):
    light = place(floor, catalog["light"], room)
    dimmer = place(floor, catalog["dimmer"], room)
    blind = place(floor, catalog["blind"], room)
    first = place(floor, catalog["switch6"], room)
    second = place(floor, catalog["switch6"], room)
    hall_light = place(floor, catalog["light"], RoomFactory(floor=floor, code="REC"))

    assert [d.code for d in (light, dimmer, blind, first, second, hall_light)] == [
        "L-SAL-01",
        "D-SAL-01",
        "B-SAL-01",
        "P-SAL-6T",
        "P-SAL-6T-2",
        "L-REC-01",
    ]


def test_loads_get_no_buttons(lights):
    assert SwitchButton.objects.filter(placed_device__in=lights).count() == 0
