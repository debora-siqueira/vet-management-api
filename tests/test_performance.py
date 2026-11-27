import math
import time
from datetime import date, timedelta

from conftest import app, db
from models import Prontuario


def login(client, usuario):
    return client.post(
        "/login",
        data={"email": usuario.email, "senha": "Senha-segura-123"},
    )


def p95_seconds(client, method, path, data=None, samples=20):
    durations = []
    for _ in range(samples):
        started = time.perf_counter()
        response = client.open(path, method=method, data=data)
        durations.append(time.perf_counter() - started)
        assert response.status_code in {200, 302}
    durations.sort()
    return durations[math.ceil(0.95 * len(durations)) - 1]


def test_rnf01_booking_confirmation_p95_under_two_seconds(
    user_factory, tutor_factory, pet_factory
):
    client = app.test_client()
    atendente = user_factory("atendente")
    vet = user_factory("veterinario")
    pet = pet_factory(tutor_factory())
    login(client, atendente)
    data = {
        "pet": str(pet.id),
        "vet": str(vet.id),
        "hora": "08:00",
    }

    durations = []
    for offset in range(1, 21):
        data["data"] = (date.today() + timedelta(days=offset)).isoformat()
        started = time.perf_counter()
        response = client.post("/agenda/agendar", data=data)
        durations.append(time.perf_counter() - started)
        assert response.status_code == 302

    durations.sort()
    p95 = durations[math.ceil(0.95 * len(durations)) - 1]
    print("CT09 agendamento p95: {:.6f}s (limite 2.000000s)".format(p95))
    assert p95 <= 2.0


def test_rnf05_history_p95_under_three_seconds(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    vet = user_factory("veterinario")
    pet = pet_factory(tutor_factory())
    for offset in range(1, 21):
        data = (date.today() - timedelta(days=offset)).isoformat()
        consulta = consulta_factory(pet, vet, data, "08:00", status="Realizada")
        prontuario = Prontuario(
            consulta_id=consulta.id,
            data=data,
            sintomas="Sintoma",
            diagnostico="Diagnostico",
            procedimentos="Procedimento",
        )
        db.session.add(prontuario)
        db.session.commit()
    login(client, vet)

    p95 = p95_seconds(client, "GET", "/historico?pet={}".format(pet.id))

    print("CT09 historico p95: {:.6f}s (limite 3.000000s)".format(p95))
    assert p95 <= 3.0


def test_rnf14_search_p95_under_two_seconds(
    client, user_factory, tutor_factory, pet_factory
):
    admin = user_factory("administrador")
    tutor = tutor_factory()
    for index in range(30):
        pet_factory(tutor, nome="Pet {}".format(index), alergias="")
    login(client, admin)

    p95 = p95_seconds(client, "GET", "/busca?q=Pet")

    print("CT09 busca p95: {:.6f}s (limite 2.000000s)".format(p95))
    assert p95 <= 2.0
