"""Páginas de proyecto, planta (subida de plano) y estancias."""

import io

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.projects.models import Floor, Project, Room
from apps.projects.services import read_image_size

from .factories import FloorFactory, ProjectFactory


def png(width=640, height=480):
    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")
    return SimpleUploadedFile("plano.png", buffer.getvalue(), content_type="image/png")


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path


@pytest.mark.django_db
def test_create_project_from_web(client):
    response = client.post("/proyectos/nuevo/", {"name": "Casa", "ga_scheme": "FUNCTION_FLOOR"})
    project = Project.objects.get()
    assert response.status_code == 302
    assert response.url == f"/proyectos/{project.pk}/"
    assert client.get(response.url).status_code == 200


@pytest.mark.django_db
def test_upload_floor_plan_stores_image_size(client):
    project = ProjectFactory()
    response = client.post(
        f"/proyectos/{project.pk}/plantas/nueva/",
        {"name": "Planta baja", "code": "pb", "order": 0, "plan_image": png(800, 600)},
    )

    assert response.status_code == 302
    floor = Floor.objects.get()
    assert (floor.code, floor.image_width, floor.image_height) == ("PB", 800, 600)
    assert client.get(f"/plantas/{floor.pk}/editor/").status_code == 200
    canvas = client.get(f"/api/v1/floors/{floor.pk}/canvas").json()
    assert canvas["floor"]["image_url"].endswith(".png")


@pytest.mark.django_db
def test_floor_code_unique_per_project(client):
    floor = FloorFactory(code="PB")
    response = client.post(f"/proyectos/{floor.project_id}/plantas/nueva/", {"name": "Otra", "code": "pb", "order": 1})
    assert response.status_code == 200
    assert "Ya hay una planta" in response.content.decode()


@pytest.mark.django_db
def test_rooms_htmx(client):
    floor = FloorFactory()
    response = client.post(f"/plantas/{floor.pk}/estancias/", {"name": "Salón", "code": "sal"}, HTTP_HX_REQUEST="true")
    assert response.status_code == 200
    assert Room.objects.get().code == "SAL"

    duplicate = client.post(f"/plantas/{floor.pk}/estancias/", {"name": "Otro", "code": "SAL"})
    assert "Ya hay una estancia" in duplicate.content.decode()

    client.post(f"/estancias/{Room.objects.get().pk}/borrar/")
    assert not Room.objects.exists()


def test_svg_size_from_attributes_and_viewbox():
    with_size = SimpleUploadedFile("a.svg", b'<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800"/>')
    with_viewbox = SimpleUploadedFile("b.svg", b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 300 200"/>')
    broken = SimpleUploadedFile("c.svg", b"no es svg")

    assert read_image_size(with_size) == (1200, 800)
    assert read_image_size(with_viewbox) == (300, 200)
    assert read_image_size(broken) is None
