# Diretoria — app no celular e acesso de fora do hospital

App **só de consulta** para o diretor, com três abas:

- **Hoje:** atendimentos do dia comparados com ontem na mesma hora, o plantão atual, o mês comparado com o mês anterior, o movimento por hora e a procedência.
- **Pacientes:** a mesma busca da aba Entradas (nome, CPF ou SUS, no sistema e nas planilhas desde ago/2021). CPF e SUS aparecem mascarados.
- **Volume:** por dia (30 dias) ou por mês (12 meses), comparação com o mês anterior, faixa etária, bairros e procedência.

## Regras (no servidor, não só na tela)

| O quê | Onde |
|---|---|
| O perfil `diretoria` só acessa `/api/v1/auth/*` e `/api/v1/diretoria/*`; qualquer outra rota devolve 403. É uma lista do que **pode**: rota nova do sistema já nasce fechada pra diretoria | `backend/app/api/deps.py` (`barrar_diretoria_fora_da_area`) |
| As rotas `/diretoria` aceitam `diretoria` e `ti` | `DiretoriaUser` |
| O painel não manda backup, lotes do BPA nem qualidade do cadastro | `diretoria_service.CHAVES_SO_TI` |
| A busca manda CPF/SUS mascarados e sem arquivo/aba/linha das planilhas | `diretoria_service._para_diretoria` |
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
6. No menu do navegador, use **Adicionar à tela inicial**. Fica um ícone "HMPCF" como se fosse um app.

Recomendado no painel do Tailscale (Access controls): liberar só o aparelho do diretor (e o do TI) para `servidor:8001`, e ativar a expiração de chave dos aparelhos.

### Não fazer

- **Não** use `tailscale serve`, `tailscale funnel`, Cloudflare Tunnel nem nenhum proxy rodando **no próprio servidor**. Com eles o pedido chega ao sistema vindo de `127.0.0.1`, e o **login automático da recepção** (`AUTO_LOGIN_LOCAL`) entraria como `recepcao` sem pedir senha. Pelo IP `100.x` direto isso não acontece.
- **Não** abra a porta 8001 no roteador.

### Limites conhecidos

- O acesso é por HTTP dentro do túnel do Tailscale, que já é criptografado. Por não ser HTTPS, o navegador cria um atalho na tela inicial, e não um app "instalado" (PWA), o que não muda nada no uso.
- O Volume vem só do sistema (2026 em diante). As planilhas manuais aparecem na busca de paciente, mas não entram nos gráficos.
- O celular precisa do Tailscale ligado. Se cair a conexão, o app mostra "Confira a conexão (Tailscale ligado?)".
