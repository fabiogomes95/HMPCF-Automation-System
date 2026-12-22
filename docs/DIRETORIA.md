# Diretoria — app no celular e acesso de fora do hospital

App **só de consulta** para o diretor, com três abas:

- **Hoje:** atendimentos do dia comparados com a média do mesmo dia da semana (últimas 4 semanas, até a mesma hora) e com ontem, o plantão atual, o mês comparado com o mês anterior, o movimento por hora, quem veio de fora de Extremoz e a procedência. No fim, o botão de notificações (só com HTTPS).
- **Pacientes:** a mesma busca da aba Entradas (nome, CPF ou SUS, no sistema e nas planilhas desde ago/2021). CPF e SUS aparecem mascarados.
- **Volume:** por dia (30 dias) ou por mês (12 meses, com o mesmo mês do ano anterior atrás de cada barra), o mês comparado com o anterior e com o mesmo mês do ano passado, de fora de Extremoz, faixa etária, bairros e procedência. No fim, **Resumo do mês (PDF)**: uma página A4 que o próprio celular salva em PDF.

No celular: tocar numa barra mostra o valor; puxar a tela pra baixo ou o botão ⟳ atualiza; deslizar da borda esquerda volta da ficha do paciente e do resumo. Se a conexão cair, a tela avisa "Sem conexão. Mostrando os dados das HH:MM" em vez de mostrar números velhos calada.

## Regras (no servidor, não só na tela)

| O quê | Onde |
|---|---|
| O perfil `diretoria` só acessa `/api/v1/auth/*` e `/api/v1/diretoria/*`, e só **lê** a Planilha e o Histórico; qualquer outra rota devolve 403. É uma lista do que **pode**: rota nova do sistema já nasce fechada pra diretoria | `backend/app/api/deps.py` (`barrar_diretoria_fora_da_area`) |
| Pelo Tailscale (de fora) só entra o login do **celular** da diretoria: perfil `diretoria`, tipo **Pessoa**. O do PC da direção (tipo PC), a TI e os demais só entram dentro do hospital | `deps.barrar_de_fora` |
| De fora, a Planilha e o Histórico vêm com CPF/SUS mascarados e a Planilha sem endereço e telefone; dentro do hospital, completos | `diretoria_service.mascarar_planilha` / `mascarar_historico` |
| As rotas `/diretoria` aceitam `diretoria` e `ti` | `DiretoriaUser` |
| O painel não manda backup, lotes do BPA nem qualidade do cadastro | `diretoria_service.CHAVES_SO_TI` |
| A busca manda CPF/SUS mascarados e sem arquivo/aba/linha das planilhas | `diretoria_service._para_diretoria` |
| A sessão do perfil `diretoria` vence em **30 dias**, mesmo com "manter conectado" (a TI cai em 12 horas; os outros perfis continuam com 1 ano) | `auth_service.ttl_sessao_horas`, `SESSION_TTL_DIRETORIA_HORAS` |
| "De fora" = cidade do cadastro diferente de `MUNICIPIO_SEDE` (padrão `EXTREMOZ`); sem cidade não entra na conta | `painel_service` (`fora_municipio`) |
| Nos 12 meses e no ano anterior, antes do 1º atendimento do sistema contam as planilhas manuais; a partir dele, só o sistema (nunca os dois no mesmo dia) | `diretoria_service._por_mes` |
| Cada paciente com cadastro no sistema que aparece numa busca fica na auditoria: `buscar_doc` (busca por CPF/SUS) ou `consultar` (busca por nome). Quem só está nas planilhas não tem cadastro e não tem como ser registrado | `diretoria_service.buscar_pacientes` |

A busca só roda quando o diretor toca em **Buscar**, e não a cada letra digitada. Assim cada pesquisa entra na auditoria uma vez só.

## Criar o login do diretor

Pela aba **Usuários** (TI), com perfil `diretoria`, ou:

```
cd backend
.venv\Scripts\python scripts\gerenciar_usuarios.py criar --username diretor --role diretoria
```

O login é **pessoal**: não compartilhe com outra pessoa. É ele que diz na auditoria quem consultou cada paciente.

## Acesso de fora: Tailscale

O sistema continua **sem nenhuma porta aberta na internet**. O Tailscale cria uma rede privada criptografada entre o servidor e os aparelhos autorizados.

1. Crie uma conta do Tailscale para o hospital (a do TI, não a pessoal do diretor).
2. **Servidor (PC da recepção):** instale o Tailscale para Windows, entre na conta e anote o IP `100.x.y.z` dele.
3. **Celular do diretor:** instale o app Tailscale (Android ou iPhone) e entre na mesma conta, ou convide o diretor como usuário.
4. Firewall do Windows: confira se a regra da porta **8001** vale para a rede do Tailscale. Ela aparece como uma rede à parte, às vezes no perfil "Público"; se não valer, a página não abre pelo `100.x`.
5. No celular, com o Tailscale ligado, abra `http://100.x.y.z:8001` (ou o nome MagicDNS do servidor) e entre com o login `diretor`.
6. No Safari, **Compartilhar › Adicionar à Tela de Início**. Fica um ícone "HMPCF" como se fosse um app.
7. **Abra pelo ícone e faça o login ali**, marcando "manter conectado". O app da tela inicial não usa o login feito no Safari.
8. No app do Tailscale do iPhone, ligue **VPN On Demand** (Ajustes do app). Sem isso, o diretor toca no ícone com a VPN desligada e acha que o sistema caiu.

Recomendado no painel do Tailscale (Access controls): liberar só o aparelho do diretor para `servidor:8001`, e ativar a expiração de chave dos aparelhos.

### Conferir antes de entregar

- [ ] Com o **Wi-Fi desligado** (4G), o app abre e carrega o Hoje. Se não abrir, é a regra do firewall no perfil "Público" (passo 4).
- [ ] Ícone com o brasão em fundo branco (não preto).
- [ ] Sair e entrar de novo funciona.
- [ ] Desligar o Tailscale mostra "Confira a conexão (Tailscale ligado?)".
- [ ] Lembrete no calendário pra renovar a chave do aparelho no Tailscale antes de vencer (ver abaixo).

### Celular perdido ou trocado

1. No painel do Tailscale (Machines), **remova o aparelho**: o acesso cai na hora, porque o sistema só é alcançável pela rede do Tailscale.
2. Na aba **Usuários** (TI), troque a senha do `diretor`: as sessões abertas caem.

### Expiração de chave

Com a expiração de chave ligada (recomendado), o aparelho sai da rede do Tailscale quando a chave vence (180 dias por padrão) e o app para de abrir. Anote a data no calendário e renove no painel (Machines › aparelho › Renew key) antes. Se preferir, desligue a expiração **só** do aparelho do diretor; nesse caso o procedimento de celular perdido é o que protege.

## HTTPS pelo Tailscale (opcional, recomendado)

Com HTTPS o cookie de sessão passa a ser `Secure`, o ícone vira app instalado de verdade e as **notificações** passam a funcionar. A porta 8001 da LAN não muda.

1. No painel do Tailscale, em **DNS**: ligue **MagicDNS** e **HTTPS Certificates**.
2. No servidor, como administrador:
   ```
   powershell -ExecutionPolicy Bypass -File scripts\servidor\instalar_https_tailscale.ps1
   ```
   Isso pega o certificado (`tailscale cert`), cria o serviço `HMPCF-Backend-TLS` (o mesmo sistema na porta **8443**, com `uvicorn --ssl-*`), abre a 8443 **só na placa do Tailscale** e agenda a renovação a cada 4 semanas.
3. No celular, apague o ícone antigo, abra `https://<nome-do-servidor>.<tailnet>.ts.net:8443` (o script mostra o endereço) e repita os passos 6 a 8.
4. Nas Access controls do Tailscale, libere `servidor:8443` para o aparelho do diretor.

Não é `tailscale serve`: o uvicorn atende o HTTPS direto, então o pedido chega com o IP do celular (100.x) e o login automático da recepção continua fora de alcance.

### Notificações

O servidor avisa no celular quando o dia passa **30%** da média do mesmo dia da semana (até a mesma hora), com pelo menos 15 atendimentos, entre 7h e 22h, **uma vez por dia**. Ajustável no `.env`: `ALERTA_MOVIMENTO_PCT`, `ALERTA_MOVIMENTO_MIN`, `ALERTA_HORA_INICIO`, `ALERTA_HORA_FIM`.

1. Gere as chaves (uma vez só):
   ```
   cd backend
   .venv\Scripts\python scripts\gerar_chaves_push.py
   ```
   Copie as duas linhas pro `backend\.env` e reinicie os dois serviços (`HMPCF-Backend-Svc` e `HMPCF-Backend-TLS`). Rode `alembic upgrade head` antes (tabela `push_inscricoes`, migração `0004`).
2. No iPhone (iOS 16.4 ou mais novo), **com o app aberto pelo ícone**, aba Hoje › **Ligar notificações** › Permitir. Chega uma notificação de teste.

Sem as chaves no `.env`, ou sem HTTPS, o botão nem aparece. A notificação não leva nome nem dado de paciente, só a contagem do dia.

## Não fazer

- **Não** use `tailscale serve`, `tailscale funnel`, Cloudflare Tunnel nem nenhum proxy rodando **no próprio servidor**. Com eles o pedido chega ao sistema vindo de `127.0.0.1`, e o **login automático da recepção** (`AUTO_LOGIN_LOCAL`) entraria como `recepcao` sem pedir senha. Pelo IP `100.x` direto isso não acontece.
- **Não** abra a porta 8001 no roteador.

## Limites conhecidos

- Sem a parte de HTTPS, o acesso é por HTTP dentro do túnel do Tailscale (já criptografado): funciona, mas sem notificações.
- Nos 12 meses e no ano anterior entram as planilhas manuais; faixa etária, bairros, procedência, "de fora" e "pacientes diferentes" vêm só do sistema (a planilha não tem esses dados).
- O resumo em PDF sai pela impressão do celular (Salvar PDF › compartilhar › Salvar em Arquivos). Nada é gerado no servidor.
- O alerta "1 por dia" fica na memória: se o servidor reiniciar no meio do dia, pode avisar de novo.
- O celular precisa do Tailscale ligado. Se cair a conexão, o app mostra "Confira a conexão (Tailscale ligado?)".
