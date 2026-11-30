# Vet Management API

Sistema web para gerenciamento de uma clínica veterinária: cadastro de tutores e
pets, agendamento de consultas, prontuários e histórico clínico. Os perfis são
administrador, atendente e veterinário.

## Autoria

Débora Maria Rosa Siqueira — matrícula 2024010329

UNIFEI — ECOT11A

## Demonstração online

https://deborasiqueira.pythonanywhere.com/

| Perfil | E-mail | Senha |
|---|---|---|
| Administrador | `admin@clinica.com` | `123456789000` |
| Atendente | `atendente@clinica.com` | `123456789000` |
| Veterinário | `vet@clinica.com` | `123456789000` |

Esses são acessos de demonstração. Não reutilize essa senha em outras contas.

## Como executar localmente

1. Clone o repositório e entre na pasta:

   ```powershell
   git clone https://github.com/debora-siqueira/vet-management-api
   cd vet-management-api
   ```

2. Crie e ative o ambiente virtual (PowerShell):

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

3. Instale as dependências:

   ```powershell
   python -m pip install -r requirements-dev.txt
   ```

4. Para inicializar uma base local descartável, execute primeiro:

   ```powershell
   python reset_db.py
   ```

   **Atenção:** esse script apaga todos os dados do banco configurado. Prossiga
   somente se for uma base local que pode ser apagada e digite
   `APAGAR TODOS OS DADOS` quando solicitado. O script recria as tabelas e as
   três contas de demonstração, solicitando a senha de cada uma (mínimo de 12
   caracteres). Para usar os acessos de demonstração acima, defina a senha
   `123456789000` para cada conta.

5. Em seguida, execute:

   ```powershell
   python seed.py
   ```

   `reset_db.py` já cria as três contas, então `seed.py` não as duplica. O seed
   apenas cria contas que estiverem ausentes e solicita as senhas nesse caso.

6. Inicie o servidor local:

   ```powershell
   python app.py
   ```

   Acesse http://127.0.0.1:5000. O servidor é iniciado por `app.py` quando
   executado diretamente.

## Como executar os testes

Com o ambiente virtual ativado, instale as dependências de desenvolvimento e
execute a suíte:

```powershell
pip install -r requirements-dev.txt
python -m pytest -v
```

Os testes usam um banco SQLite em memória e dados/usuários criados pelas
fixtures. Não acessam o site publicado nem usam dados reais. A suíte cobre a
inativação do tutor e de todos os seus pets quando há consultas vinculadas, e a
exclusão física do tutor e dos pets quando não há consultas. A execução atual
tem 38 testes aprovados e nenhum `xfail`.
