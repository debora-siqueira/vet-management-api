# Checklist de testes manuais

## Acessos de demonstração

Use uma instalação local e contas de demonstração:

| Perfil | E-mail |
|---|---|
| Administrador | `admin@clinica.com` |
| Atendente | `atendente@clinica.com` |
| Veterinário | `vet@clinica.com` |

O script `seed.py` solicita que a senha inicial de cada conta seja definida e
confirmada interativamente. Não há senhas de demonstração fixas no repositório;
use as senhas definidas para a instalação local. Não use dados ou credenciais
reais de pacientes.

## CU01 — Agendamento de consultas

Pré-condição: contas locais criadas; atendente autenticado; tutor, pet e veterinário
cadastrados. Use datas futuras e dados de teste.

### Fluxo principal

- [ ] Entrar como atendente e abrir a agenda.
- [ ] Confirmar que consultas do dia e horários ocupados estão sinalizados.
- [ ] Escolher horário livre, pet e veterinário.
- [ ] Agendar e confirmar que a consulta aparece como **Agendada**.

### Alternativas

- [ ] **A1 — Reagendar:** selecionar “Reagendar” numa consulta agendada; confirmar
      que o formulário apresenta os dados atuais, o horário antigo fica livre e
      o novo horário é salvo.
- [ ] **A2 — Horário ocupado:** tentar reservar um horário já ocupado para o
      veterinário; confirmar o aviso e a sugestão de próximo horário livre.
- [ ] **A3 — Inatividade:** deixar a sessão sem atividade por 10 minutos; tentar
      abrir uma rota protegida e confirmar o retorno ao login.

### Exceções

- [ ] **E1 — Seleção obrigatória:** enviar sem pet ou sem veterinário; confirmar
      que a consulta não é criada e que uma mensagem é exibida.
- [ ] **E2 — Data/horário inválido:** tentar data passada e horário fora do
      expediente; confirmar bloqueio e explicação do motivo.
- [ ] **E3 — Falha ao agendar:** provocar uma falha controlada, por exemplo uma
      colisão de horário; confirmar o aviso e que os valores preenchidos continuam
      no formulário.

## CU02 — Registro de prontuário

Pré-condição: veterinário autenticado e consulta agendada que esteja atribuída
àquela conta.

### Fluxo principal

- [ ] Abrir a consulta atribuída na agenda/prontuário.
- [ ] Confirmar a ficha do pet e preencher data, sintomas, observações,
      diagnóstico, procedimentos, medicações e orientações.
- [ ] Salvar e confirmar que o registro fica vinculado à consulta e ao pet e que
      a consulta passa para **Realizada**.

### Alternativas

- [ ] **A1 — Histórico prévio:** abrir o atendimento e consultar registros
      anteriores do mesmo pet antes de preencher.
- [ ] **A2 — Alergias:** confirmar que as alergias aparecem junto ao campo de
      medicações.
- [ ] **A3:** não definido para CU02 no documento de requisitos; não há cenário
      adicional a executar.

### Exceções

- [ ] **E1 — Obrigatórios em branco:** deixar data, sintomas, diagnóstico ou
      procedimentos inválidos/em branco; confirmar que o salvamento é bloqueado
      e os campos são destacados.
- [ ] **E2 — Sessão expirada:** enviar o prontuário após expiração; autenticar-se
      novamente como o veterinário responsável e recuperar o rascunho dentro de
      30 minutos.
- [ ] **E3 — Perfil não autorizado:** entrar como atendente e tentar abrir um
      prontuário; confirmar acesso negado e ausência de dados clínicos na resposta.

## Registro da execução

- [ ] Anotar data, versão do sistema, perfil usado e resultado de cada item.
- [ ] Não alterar dados reais; fazer a execução apenas em ambiente local.
- [ ] Para CU01 A3, aguardar os 10 minutos completos sem atividade antes de
      considerar o resultado.
