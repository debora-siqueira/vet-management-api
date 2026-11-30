import json
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from http.cookies import SimpleCookie
from urllib.parse import urlsplit

import pytest
from sqlalchemy.exc import IntegrityError
from werkzeug.routing import IntegerConverter
from flask import url_for

from app import HORARIOS
from conftest import app, db
from models import Consulta, Pet, Prontuario, RascunhoProntuario, Tutor, Usuario


def login(client, usuario, senha="Senha-segura-123"):
    return client.post(
        "/login",
        data={"email": usuario.email, "senha": senha},
        follow_redirects=False,
    )


def test_ct01_all_routes_require_authentication(client):
    protected = set()
    with app.test_request_context():
        for rule in app.url_map.iter_rules():
            if rule.endpoint in {"login", "static"}:
                continue
            values = {
                name: 1 if isinstance(rule._converters[name], IntegerConverter) else "x"
                for name in rule.arguments
            }
            path = url_for(rule.endpoint, **values)
            for method in rule.methods.intersection({"GET", "POST"}):
                protected.add((path, method))

    for path, method in sorted(protected):
        response = client.open(path, method=method, follow_redirects=False)
        assert response.status_code == 302, "{} {}".format(method, path)
        assert urlsplit(response.location).path == "/login"


def test_ct01_login_rejects_bad_credentials_and_uses_ten_minute_session(
    client, user_factory
):
    usuario = user_factory("atendente")

    response = client.post(
        "/login", data={"email": usuario.email, "senha": "senha-incorreta"}
    )

    assert response.status_code == 200
    assert "incorretos" in response.get_data(as_text=True)
    assert app.permanent_session_lifetime == timedelta(minutes=10)

    login_response = login(client, usuario)
    with client.session_transaction() as sess:
        assert sess.permanent is True
    cookie = SimpleCookie()
    cookie.load(login_response.headers["Set-Cookie"])
    expira_em = parsedate_to_datetime(cookie["session"]["expires"])
    restante = expira_em - datetime.now(expira_em.tzinfo)
    assert timedelta(minutes=9) < restante <= timedelta(minutes=10)


def test_ct01_inactive_user_cannot_login(client, user_factory):
    usuario = user_factory("atendente", ativo=False)

    response = client.post(
        "/login", data={"email": usuario.email, "senha": "Senha-segura-123"}
    )

    assert response.status_code == 200
    assert "E-mail ou senha incorretos" in response.get_data(as_text=True)


def test_ct02_password_is_stored_only_as_hash(user_factory):
    senha = "Senha-segura-123"
    usuario = user_factory("veterinario", senha=senha)

    persisted = db.session.get(Usuario, usuario.id)
    assert persisted.senha_hash != senha
    assert persisted.check_senha(senha)
    assert "senha" not in Usuario.__table__.columns


def test_ct03_admin_creates_users_with_password_policy_and_crmv(
    client, user_factory
):
    admin = user_factory("administrador")
    login(client, admin)

    response = client.post(
        "/usuarios",
        data={
            "nome": "Nova Veterinaria",
            "email": "nova@example.test",
            "perfil": "veterinario",
            "crmv": "CRMV-456",
            "senha": "Senha-forte-456",
        },
        follow_redirects=True,
    )

    criada = Usuario.query.filter_by(email="nova@example.test").one()
    assert criada.crmv == "CRMV-456"
    assert criada.check_senha("Senha-forte-456")
    assert "Usuário cadastrado" in response.get_data(as_text=True)

    client.post(
        "/usuarios",
        data={
            "nome": "Sem CRMV",
            "email": "sem-crmv@example.test",
            "perfil": "veterinario",
            "senha": "Senha-forte-456",
        },
    )
    client.post(
        "/usuarios",
        data={
            "nome": "Senha Curta",
            "email": "curta@example.test",
            "perfil": "atendente",
            "senha": "curta",
        },
    )
    assert Usuario.query.filter_by(email="sem-crmv@example.test").first() is None
    assert Usuario.query.filter_by(email="curta@example.test").first() is None


def test_ct03_user_can_edit_own_profile_and_change_password(client, user_factory):
    usuario = user_factory("atendente")
    login(client, usuario)

    response = client.post(
        "/perfil",
        data={"nome": "Nome Atualizado", "email": "novo-email@example.test"},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert db.session.get(Usuario, usuario.id).nome == "Nome Atualizado"

    client.post(
        "/perfil/senha",
        data={
            "atual": "Senha-segura-123",
            "nova": "Outra-senha-456",
            "confirma": "Outra-senha-456",
        },
    )
    assert db.session.get(Usuario, usuario.id).check_senha("Outra-senha-456")

    client.post(
        "/perfil/senha",
        data={
            "atual": "Outra-senha-456",
            "nova": "curta",
            "confirma": "curta",
        },
    )
    assert db.session.get(Usuario, usuario.id).check_senha("Outra-senha-456")


def test_ct03_admin_can_edit_and_deactivate_accounts_with_history(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    admin = user_factory("administrador")
    vet = user_factory("veterinario", email="vet-to-edit@example.test")
    pet = pet_factory(tutor_factory())
    consulta = consulta_factory(
        pet, vet, (date.today() + timedelta(days=1)).isoformat()
    )
    login(client, admin)

    client.post(
        "/usuarios/{}/editar".format(vet.id),
        data={
            "nome": "Veterinario Atualizado",
            "email": "vet-atualizado@example.test",
            "perfil": "veterinario",
            "crmv": "CRMV-789",
            "senha": "",
        },
    )
    client.post("/usuarios/{}/inativar".format(vet.id))

    persistido = db.session.get(Usuario, vet.id)
    assert persistido.nome == "Veterinario Atualizado"
    assert persistido.email == "vet-atualizado@example.test"
    assert persistido.crmv == "CRMV-789"
    assert persistido.ativo is False
    assert db.session.get(Consulta, consulta.id).vet_id == vet.id


@pytest.mark.parametrize(
    "perfil, status",
    [("administrador", 200), ("atendente", 302), ("veterinario", 302)],
)
def test_ct03_only_admin_manages_user_accounts(
    client, user_factory, perfil, status
):
    usuario = user_factory(perfil)
    login(client, usuario)

    assert client.get("/usuarios").status_code == status


def test_ct04_tutor_cpf_must_be_valid_and_unique(
    client, user_factory, tutor_factory
):
    atendente = user_factory("atendente")
    tutor_factory()
    login(client, atendente)

    invalid = client.post(
        "/tutores",
        data={"nome": "CPF Invalido", "cpf": "111.111.111-11", "telefone": "11999"},
    )
    duplicate = client.post(
        "/tutores",
        data={
            "nome": "CPF Repetido",
            "cpf": "52998224725",
            "telefone": "11999",
        },
    )

    assert invalid.status_code == 302
    assert duplicate.status_code == 302
    assert Tutor.query.count() == 1


def test_ct04_pet_is_linked_to_one_tutor_and_can_be_edited(
    client, user_factory, tutor_factory, pet_factory
):
    atendente = user_factory("atendente")
    tutor = tutor_factory()
    outro_tutor = tutor_factory(nome="Outro Tutor", cpf="168.995.350-09")
    pet = pet_factory(tutor)
    login(client, atendente)

    response = client.post(
        "/pets/{}/editar".format(pet.id),
        data={
            "nome": "Rex Atualizado",
            "tutor_id": str(outro_tutor.id),
            "raca": "Labrador",
            "sexo": "Macho",
            "idade": "6",
            "peso": "14.2",
            "alergias": "amoxicilina",
        },
    )

    atualizado = db.session.get(Pet, pet.id)
    assert response.status_code == 302
    assert atualizado.nome == "Rex Atualizado"
    assert atualizado.tutor_id == outro_tutor.id
    assert atualizado.alergias == "amoxicilina"


def test_ct04_tutor_can_be_edited_without_changing_cpf(
    client, user_factory, tutor_factory
):
    atendente = user_factory("atendente")
    tutor = tutor_factory()
    login(client, atendente)

    response = client.post(
        "/tutores/{}/editar".format(tutor.id),
        data={
            "nome": "Nome Corrigido",
            "cpf": tutor.cpf,
            "telefone": "11988887777",
            "email": "corrigido@example.test",
            "endereco": "Rua Nova",
        },
    )

    atualizado = db.session.get(Tutor, tutor.id)
    assert response.status_code == 302
    assert atualizado.nome == "Nome Corrigido"
    assert atualizado.telefone == "11988887777"
    assert atualizado.email == "corrigido@example.test"


def test_ct05_deleting_records_with_history_inactivates_and_preserves_them(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    atendente = user_factory("atendente")
    tutor = tutor_factory()
    pet = pet_factory(tutor)
    vet = user_factory("veterinario")
    consulta = consulta_factory(pet, vet, (date.today() + timedelta(days=1)).isoformat())
    login(client, atendente)

    client.post("/tutores/{}/excluir".format(tutor.id))

    assert db.session.get(Tutor, tutor.id).ativo is False
    assert db.session.get(Pet, pet.id).ativo is False
    assert db.session.get(Consulta, consulta.id) is not None


def test_ct05_deleting_tutor_with_history_inactivates_tutor_and_all_pets(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    atendente = user_factory("atendente")
    tutor = tutor_factory()
    pet_com_historico = pet_factory(tutor, nome="Pet Com Consulta")
    pet_sem_historico = pet_factory(tutor, nome="Pet Sem Consulta", alergias="")
    vet = user_factory("veterinario")
    consulta_factory(
        pet_com_historico, vet, (date.today() + timedelta(days=1)).isoformat()
    )
    login(client, atendente)

    client.post("/tutores/{}/excluir".format(tutor.id))

    tutor_salvo = db.session.get(Tutor, tutor.id)
    pet_com_historico_salvo = db.session.get(Pet, pet_com_historico.id)
    pet_sem_historico_salvo = db.session.get(Pet, pet_sem_historico.id)
    assert tutor_salvo is not None
    assert tutor_salvo.ativo is False
    assert pet_com_historico_salvo is not None
    assert pet_com_historico_salvo.ativo is False
    assert pet_sem_historico_salvo is not None
    assert pet_sem_historico_salvo.ativo is False


def test_ct05_deleting_records_without_history_removes_tutor_and_pet(
    client, user_factory, tutor_factory, pet_factory
):
    atendente = user_factory("atendente")
    tutor = tutor_factory()
    pet = pet_factory(tutor)
    login(client, atendente)

    client.post("/tutores/{}/excluir".format(tutor.id))

    assert db.session.get(Tutor, tutor.id) is None
    assert db.session.get(Pet, pet.id) is None


def test_ct05_deleting_pet_preserves_or_removes_it_based_on_history(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    atendente = user_factory("atendente")
    tutor = tutor_factory()
    com_historico = pet_factory(tutor, nome="Historico")
    sem_historico = pet_factory(tutor, nome="Sem Historico", alergias="")
    vet = user_factory("veterinario")
    consulta_factory(
        com_historico, vet, (date.today() + timedelta(days=2)).isoformat()
    )
    login(client, atendente)

    client.post("/pets/{}/excluir".format(com_historico.id))
    client.post("/pets/{}/excluir".format(sem_historico.id))

    assert db.session.get(Pet, com_historico.id).ativo is False
    assert db.session.get(Pet, sem_historico.id) is None


def test_ct06_database_prevents_duplicate_vet_slots_but_allows_cancelled_slot(
    user_factory, tutor_factory, pet_factory, consulta_factory
):
    vet = user_factory("veterinario")
    tutor = tutor_factory()
    pet = pet_factory(tutor)
    data = (date.today() + timedelta(days=1)).isoformat()
    consulta_factory(pet, vet, data)

    db.session.add(
        Consulta(pet_id=pet.id, vet_id=vet.id, data=data, hora="08:00")
    )
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()

    db.session.add(
        Consulta(
            pet_id=pet.id,
            vet_id=vet.id,
            data=data,
            hora="08:00",
            status="Cancelada",
        )
    )
    db.session.commit()
    assert Consulta.query.filter_by(vet_id=vet.id, data=data, hora="08:00").count() == 2


def test_ct06_booking_requires_pet_and_vet_and_rejects_past_or_closed_hours(
    client, user_factory, tutor_factory, pet_factory
):
    atendente = user_factory("atendente")
    vet = user_factory("veterinario")
    pet = pet_factory(tutor_factory())
    login(client, atendente)

    missing_vet = client.post(
        "/agenda/agendar",
        data={
            "pet": str(pet.id),
            "vet": "",
            "data": (date.today() + timedelta(days=1)).isoformat(),
            "hora": "08:00",
        },
    )
    past = client.post(
        "/agenda/agendar",
        data={
            "pet": str(pet.id),
            "vet": str(vet.id),
            "data": (date.today() - timedelta(days=1)).isoformat(),
            "hora": "08:00",
        },
    )
    outside_hours = client.post(
        "/agenda/agendar",
        data={
            "pet": str(pet.id),
            "vet": str(vet.id),
            "data": (date.today() + timedelta(days=1)).isoformat(),
            "hora": "18:00",
        },
    )

    assert missing_vet.status_code == 200
    assert past.status_code == 200
    assert outside_hours.status_code == 200
    assert Consulta.query.count() == 0
    assert "Selecione o animal e o veterinário" in missing_vet.get_data(as_text=True)
    assert "data ou horário passado" in past.get_data(as_text=True)
    assert "fora do expediente" in outside_hours.get_data(as_text=True)
    assert HORARIOS[0] == "08:00"
    assert HORARIOS[-1] == "17:30"
    assert len(HORARIOS) == 20


def test_ct06_schedule_conflict_suggests_next_slot_and_preserves_form(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    atendente = user_factory("atendente")
    vet = user_factory("veterinario")
    pet = pet_factory(tutor_factory())
    data = (date.today() + timedelta(days=1)).isoformat()
    consulta_factory(pet, vet, data, "08:00")
    login(client, atendente)

    response = client.post(
        "/agenda/agendar",
        data={"pet": str(pet.id), "vet": str(vet.id), "data": data, "hora": "08:00"},
    )
    page = response.get_data(as_text=True)
    occupied = client.get(
        "/agenda/horarios-ocupados?vet={}&data={}&hora=08:00".format(vet.id, data)
    )

    assert response.status_code == 200
    assert "Horário ocupado" in page
    assert "Próximo horário livre" in page
    assert 'value="{}"'.format(data) in page
    assert 'value="08:00" selected' in page
    assert occupied.status_code == 200
    assert occupied.json["horarios"] == ["08:00"]
    assert occupied.json["sugestao"] == {"data": data, "hora": "08:30"}
    assert "opt.disabled = ocupado || passado" in client.get("/agenda").get_data(
        as_text=True
    )
    assert "ocupado" in client.get("/agenda").get_data(as_text=True)


def test_ct06_cancel_and_reschedule_release_the_old_slot(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    atendente = user_factory("atendente")
    vet = user_factory("veterinario")
    pet = pet_factory(tutor_factory())
    data = (date.today() + timedelta(days=1)).isoformat()
    original = consulta_factory(pet, vet, data, "08:00")
    login(client, atendente)

    reagendada = client.post(
        "/agenda/{}/reagendar".format(original.id),
        data={"vet": str(vet.id), "data": data, "hora": "08:30"},
    )
    reuso = client.post(
        "/agenda/agendar",
        data={"pet": str(pet.id), "vet": str(vet.id), "data": data, "hora": "08:00"},
    )
    assert reagendada.status_code == 302
    assert reuso.status_code == 302
    assert Consulta.query.filter_by(data=data, hora="08:00").count() == 1

    nova = Consulta.query.filter_by(data=data, hora="08:00").one()
    client.post("/agenda/{}/cancelar".format(nova.id))
    assert db.session.get(Consulta, nova.id).status == "Cancelada"
    client.post(
        "/agenda/agendar",
        data={"pet": str(pet.id), "vet": str(vet.id), "data": data, "hora": "08:00"},
    )
    assert Consulta.query.filter_by(data=data, hora="08:00").count() == 2


def test_ct07_veterinarian_saves_record_and_sees_allergies_and_history(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    vet = user_factory("veterinario")
    tutor = tutor_factory()
    pet = pet_factory(tutor, alergias="penicilina")
    data = (date.today() + timedelta(days=1)).isoformat()
    consulta = consulta_factory(pet, vet, data)
    login(client, vet)

    form = client.get("/prontuario/{}".format(consulta.id))
    assert "penicilina" in form.get_data(as_text=True)

    response = client.post(
        "/prontuario/{}".format(consulta.id),
        data={
            "data": date.today().isoformat(),
            "sintomas": "Tosse",
            "observacoes": "Observacao",
            "diagnostico": "Gripe",
            "procedimentos": "Exame",
            "medicacoes": "Repouso",
            "orientacoes": "Retorno",
        },
    )

    prontuario = Prontuario.query.filter_by(consulta_id=consulta.id).one()
    assert response.status_code == 302
    assert db.session.get(Consulta, consulta.id).status == "Realizada"
    assert prontuario.sintomas == "Tosse"
    assert prontuario.observacoes == "Observacao"
    assert prontuario.diagnostico == "Gripe"
    assert prontuario.procedimentos == "Exame"
    assert prontuario.medicacoes == "Repouso"
    assert prontuario.orientacoes == "Retorno"
    historico = client.get("/historico?pet={}".format(pet.id))
    assert historico.status_code == 200
    assert "Gripe" in historico.get_data(as_text=True)


def test_ct07_record_requires_mandatory_fields(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    vet = user_factory("veterinario")
    pet = pet_factory(tutor_factory())
    consulta = consulta_factory(
        pet, vet, (date.today() + timedelta(days=1)).isoformat()
    )
    login(client, vet)

    response = client.post(
        "/prontuario/{}".format(consulta.id),
        data={
            "data": date.today().isoformat(),
            "sintomas": "",
            "diagnostico": "Diagnostico",
            "procedimentos": "Procedimento",
        },
    )

    assert response.status_code == 200
    assert "Preencha os campos obrigatórios" in response.get_data(as_text=True)
    assert Prontuario.query.filter_by(consulta_id=consulta.id).first() is None
    assert db.session.get(Consulta, consulta.id).status == "Agendada"


@pytest.mark.parametrize(
    "perfil, expected_status",
    [("administrador", 302), ("atendente", 302), ("veterinario", 200)],
)
def test_ct07_only_vets_can_read_records_and_history(
    client, user_factory, perfil, expected_status
):
    usuario = user_factory(perfil)
    login(client, usuario)

    assert client.get("/prontuario").status_code == expected_status
    assert client.get("/historico").status_code == expected_status


def test_ct07_only_responsible_vet_can_read_or_edit_record(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    responsavel = user_factory("veterinario", email="responsavel@example.test")
    outro_vet = user_factory("veterinario", email="outro@example.test")
    pet = pet_factory(tutor_factory())
    consulta = consulta_factory(
        pet, responsavel, (date.today() + timedelta(days=1)).isoformat()
    )
    login(client, outro_vet)

    response = client.get("/prontuario/{}".format(consulta.id))

    assert response.status_code == 302
    assert Prontuario.query.filter_by(consulta_id=consulta.id).first() is None


def test_ct07_expired_login_preserves_and_restores_record_draft(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    vet = user_factory("veterinario")
    pet = pet_factory(tutor_factory())
    consulta = consulta_factory(
        pet, vet, (date.today() + timedelta(days=1)).isoformat()
    )
    dados = {
        "data": date.today().isoformat(),
        "sintomas": "Sintomas rascunho",
        "observacoes": "Observacoes rascunho",
        "diagnostico": "Diagnostico rascunho",
        "procedimentos": "Procedimentos rascunho",
        "medicacoes": "Medicacoes rascunho",
        "orientacoes": "Orientacoes rascunho",
    }

    response = client.post("/prontuario/{}".format(consulta.id), data=dados)
    draft = RascunhoProntuario.query.one()
    assert response.status_code == 302
    assert draft.consulta_id == consulta.id
    assert json.loads(draft.dados) == dados
    assert timedelta(minutes=29) < draft.expira_em - datetime.utcnow() <= timedelta(
        minutes=30
    )

    login_response = login(client, vet)
    assert login_response.status_code == 302
    assert login_response.location.endswith("/prontuario/{}".format(consulta.id))
    restored = client.get(login_response.location)
    assert "Sintomas rascunho" in restored.get_data(as_text=True)
    assert RascunhoProntuario.query.count() == 1


def test_ct08_search_and_dashboard_show_expected_records(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    usuario = user_factory("administrador")
    tutor = tutor_factory(nome="Joana Tutora")
    pet = pet_factory(tutor, nome="Luna")
    vet = user_factory("veterinario")
    hoje = date.today().isoformat()
    amanha = (date.today() + timedelta(days=1)).isoformat()
    depois = (date.today() + timedelta(days=8)).isoformat()
    consulta_factory(pet, vet, hoje, "17:00")
    consulta_factory(pet, vet, amanha, "08:00")
    consulta_factory(pet, vet, depois, "08:00")
    login(client, usuario)

    busca_pet = client.get("/busca?q=Luna")
    busca_tutor = client.get("/busca?q=Joana")
    dashboard = client.get("/")

    assert "Luna" in busca_pet.get_data(as_text=True)
    assert "Joana Tutora" in busca_tutor.get_data(as_text=True)
    conteudo = dashboard.get_data(as_text=True)
    assert "Casos de hoje" in conteudo
    assert "Próximas consultas" in conteudo
    assert conteudo.count("Luna") == 2


def test_ct08_admin_can_see_and_reactivate_inactive_records(
    client, user_factory, tutor_factory, pet_factory
):
    admin = user_factory("administrador")
    tutor = tutor_factory(ativo=False)
    pet = pet_factory(tutor, ativo=False)
    login(client, admin)

    page = client.get("/tutores-pets")
    assert "Tutor Teste" in page.get_data(as_text=True)
    assert "Reativar" in page.get_data(as_text=True)
    client.post("/tutores/{}/reativar".format(tutor.id))
    client.post("/pets/{}/reativar".format(pet.id))
    assert db.session.get(Tutor, tutor.id).ativo is True
    assert db.session.get(Pet, pet.id).ativo is True


@pytest.mark.parametrize(
    "perfil, can_write",
    [("administrador", False), ("atendente", True), ("veterinario", False)],
)
def test_permission_matrix_limits_write_forms_and_routes(
    client, user_factory, tutor_factory, pet_factory, perfil, can_write
):
    tutor = tutor_factory()
    pet = pet_factory(tutor)
    vet = user_factory("veterinario", email="clinicvet@permissions.test")
    usuario = user_factory(perfil, email="{}@permissions.test".format(perfil))
    login(client, usuario)
    tutor_page = client.get("/tutores-pets").get_data(as_text=True)
    agenda_page = client.get("/agenda").get_data(as_text=True)
    if can_write:
        assert 'action="/tutores"' in tutor_page
        assert 'action="/agenda/agendar"' in agenda_page
        response = client.post(
            "/agenda/agendar",
            data={
                "pet": str(pet.id),
                "vet": str(vet.id),
                "data": (date.today() + timedelta(days=1)).isoformat(),
                "hora": "08:00",
            },
        )
        assert response.status_code == 302
    else:
        assert 'action="/tutores"' not in tutor_page
        assert 'action="/agenda/agendar"' not in agenda_page
        assert client.post("/agenda/agendar").status_code == 302


def test_ct09_occupied_slots_are_returned_separately_from_cancelled_slots(
    client, user_factory, tutor_factory, pet_factory, consulta_factory
):
    atendente = user_factory("atendente")
    vet = user_factory("veterinario")
    pet = pet_factory(tutor_factory())
    data = (date.today() + timedelta(days=1)).isoformat()
    consulta_factory(pet, vet, data, "08:00")
    consulta_factory(pet, vet, data, "08:30", status="Cancelada")
    login(client, atendente)

    response = client.get(
        "/agenda/horarios-ocupados?vet={}&data={}".format(vet.id, data)
    )

    assert response.json["horarios"] == ["08:00"]


def test_attendant_cannot_view_inactive_records_or_reactivate_them(
    client, user_factory, tutor_factory
):
    atendente = user_factory("atendente")
    tutor = tutor_factory(ativo=False)
    login(client, atendente)

    page = client.get("/tutores-pets")
    response = client.post("/tutores/{}/reativar".format(tutor.id))

    assert "Tutor Teste" not in page.get_data(as_text=True)
    assert response.status_code == 302
    assert db.session.get(Tutor, tutor.id).ativo is False
