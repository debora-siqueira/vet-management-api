import os

import pytest

_original_database_url = os.environ.get("DATABASE_URL")
os.environ["DATABASE_URL"] = "sqlite://"
try:
    from app import app, db
    from models import Consulta, Pet, Prontuario, RascunhoProntuario, Tutor, Usuario
finally:
    if _original_database_url is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = _original_database_url

app.config.update(TESTING=True, SECRET_KEY="pytest-only-secret")


@pytest.fixture(autouse=True)
def reset_database():
    with app.app_context():
        db.session.remove()
        db.drop_all()
        db.create_all()
        yield
        db.session.remove()
        db.drop_all()


@pytest.fixture
def client():
    return app.test_client()


@pytest.fixture
def user_factory():
    def create(perfil, email=None, senha="Senha-segura-123", nome=None,
               crmv=None, ativo=True):
        email = email or "{}@example.test".format(perfil)
        usuario = Usuario(
            nome=nome or perfil.title(),
            email=email,
            perfil=perfil,
            crmv=crmv or ("CRMV-123" if perfil == "veterinario" else None),
            ativo=ativo,
        )
        usuario.set_senha(senha)
        db.session.add(usuario)
        db.session.commit()
        return usuario

    return create


@pytest.fixture
def tutor_factory():
    def create(nome="Tutor Teste", cpf="529.982.247-25", ativo=True):
        tutor = Tutor(
            nome=nome,
            cpf=cpf,
            telefone="11999999999",
            ativo=ativo,
        )
        db.session.add(tutor)
        db.session.commit()
        return tutor

    return create


@pytest.fixture
def pet_factory():
    def create(tutor, nome="Rex", ativo=True, alergias="penicilina"):
        pet = Pet(
            nome=nome,
            raca="Vira-lata",
            sexo="Macho",
            idade=5,
            peso=12.5,
            alergias=alergias,
            tutor_id=tutor.id,
            ativo=ativo,
        )
        db.session.add(pet)
        db.session.commit()
        return pet

    return create


@pytest.fixture
def consulta_factory():
    def create(pet, vet, data, hora="08:00", status="Agendada"):
        consulta = Consulta(
            pet_id=pet.id,
            vet_id=vet.id,
            data=data,
            hora=hora,
            status=status,
        )
        db.session.add(consulta)
        db.session.commit()
        return consulta

    return create
