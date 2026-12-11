from ets_export.domain import (
    ActionType as A,
    ButtonActionIn,
    FloorIn,
    LoadIn,
    LoadKind as K,
    PressType as P,
    ProjectIn,
    RoomIn,
    SceneIn,
    TerminalIn,
)


def sample_project() -> ProjectIn:
    """Two floors, 5 lights (1 dimmer), 2 blinds, a 6-key switch with 'Apagar todo'."""
    return ProjectIn(
        name="Casa Demo",
        floors=[FloorIn(1, "Planta baja", 0), FloorIn(2, "Planta 1", 1)],
        rooms=[RoomIn(10, "Salón", 1), RoomIn(11, "Cocina", 1), RoomIn(20, "Habitación 1", 2)],
        loads=[
            LoadIn(100, "L-SAL-01", "Luz techo", K.LIGHT_DIMMER, 1, 10),
            LoadIn(101, "L-SAL-02", "Apliques", K.LIGHT_SWITCH, 1, 10),
            LoadIn(102, "L-COC-01", "Luz techo", K.LIGHT_SWITCH, 1, 11),
            LoadIn(103, "B-SAL-01", "Persiana", K.BLIND, 1, 10),
            LoadIn(200, "L-HAB1-01", "Luz techo", K.LIGHT_SWITCH, 2, 20),
            LoadIn(201, "L-HAB1-02", "Lectura", K.LIGHT_SWITCH, 2, 20),
            LoadIn(202, "B-HAB1-01", "Persiana", K.BLIND, 2, 20),
        ],
        scenes=[SceneIn(1, "Noche"), SceneIn(2, "Cine", number=5)],
        actions=[
            ButtonActionIn(1, "P-SAL-6T", 1, P.SHORT, A.TOGGLE, (100,)),
            ButtonActionIn(2, "P-SAL-6T", 1, P.LONG, A.DIM_UP, (100,)),
            ButtonActionIn(3, "P-SAL-6T", 2, P.SHORT, A.TOGGLE, (101,)),
            ButtonActionIn(4, "P-SAL-6T", 3, P.SHORT, A.BLIND_UP, (103,)),
            ButtonActionIn(5, "P-SAL-6T", 4, P.SHORT, A.BLIND_DOWN, (103,)),
            ButtonActionIn(6, "P-SAL-6T", 5, P.SHORT, A.SCENE, scene_id=2),
            # "Apagar todo": 1 key -> every light OFF
            ButtonActionIn(7, "P-SAL-6T", 6, P.SHORT, A.OFF, (100, 101, 102, 200, 201)),
            # Same set from another switch must reuse the same central GA
            ButtonActionIn(8, "P-HAB1-4T", 4, P.LONG, A.OFF, (201, 200, 102, 101, 100)),
            ButtonActionIn(9, "P-HAB1-4T", 1, P.SHORT, A.SCENE, scene_id=1),
            # All blinds down
            ButtonActionIn(10, "P-HAB1-4T", 2, P.LONG, A.BLIND_DOWN, (103, 202)),
        ],
        terminals=[
            TerminalIn(100, "GVS Dimmer 4ch (A1)", "1", "Q2 MCB 10A", "Cuadro general", 2, 1),
            TerminalIn(101, "GVS 16ch (A2)", "A", "Q3 MCB 10A", "Cuadro general", 2, 5),
            TerminalIn(102, "GVS 16ch (A2)", "B", "Q3 MCB 10A", "Cuadro general", 2, 5),
            TerminalIn(103, "GVS Persianas 4ch (A3)", "1", "Q4 MCB 16A", "Cuadro general", 3, 1),
        ],
    )
