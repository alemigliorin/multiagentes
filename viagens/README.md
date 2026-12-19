# Portal de viagens da família

Planejamento e acompanhamento das viagens da família: tarefas com prazo, custos, reservas e roteiro dia a dia com fotos. Funciona no notebook e no celular (dá para adicionar à tela inicial do iPhone) e mostra na hora o que o outro mudou.

Mora neste repositório para usar o mesmo login, o mesmo Supabase e o mesmo deploy do Multiagentes, mas é um site à parte: `https://viagens.migliorinlabs.cloud`.

- **Site estático, sem build:** `index.html`, `app.js`, `estilo.css`. O `supabase-js` entra na imagem, copiado do npm numa versão fixa (sem CDN).
- **Dados:** schema `viagens` no Supabase do Multiagentes (`sql/schema.sql`), com regras de acesso no banco. Fotos enviadas pelo celular ficam no bucket público `viagens-fotos`, com nomes aleatórios.
- **Login:** e-mail e senha, as mesmas contas do Multiagentes. Só entra quem tem `viagens` em `app_metadata.apps` (veja o topo do `sql/schema.sql`). A senha pode ser trocada pelo botão **Senha** e vale nos dois apps.
- **Leitura por agentes:** uma conta com `viagens-leitura` (e sem `viagens`) lê viagens, dias, atividades, reservas e tarefas e não grava nada. É a conta que o Hermes usa para responder no WhatsApp com o roteiro do dia, as pendências e os lembretes de horário. Veja o bloco "Leitura só" no fim do `sql/schema.sql`.
- **Publicação:** imagem `multiagentes-viagens` (nginx), montada e publicada pelo mesmo `deploy.yml`, com a mesma aprovação.
- **Planejador de Viagens:** **Revisar viagem** (no topo da viagem) e **Gerar checklist** (em Preparativos) chamam o backend do Multiagentes (`apiUrl` no `config.js`; na imagem, a variável `NEXT_PUBLIC_API_URL`). O agente só propõe: as propostas ficam guardadas na tabela `propostas` como pendentes (o backend grava, com a conta de quem pediu), e viram tarefa quando alguém clica em **Criar tarefa**, na hora ou depois pelo aviso **Ver propostas** em Preparativos; **Descartar** marca a proposta, e o Planejador não a sugere de novo. Quem grava a tarefa é o portal, com a conta de quem clicou. As propostas não entram no Exportar/Importar.

Na tela inicial, **Montar viagem com IA** abre uma conversa com o Assistente (fase 3c; no código, `condutor_viagem`), que monta a viagem por etapas (entender, destino, esqueleto) e vai preenchendo o esboço ao lado: quem vai, quando, orçamento, opções de destino, bases, transporte, custos em blocos e pontos de atenção. O rascunho é compartilhado (tabelas `rascunhos` e `mensagens`, fora da conta de leitura) e aparece em **Em planejamento** até ser arquivado ou virar viagem. Os arquivados ficam recolhidos no fim da tela inicial, com **Reabrir** e, para o administrador, **Apagar** (de vez, com a conversa). Com o destino escolhido, **Montar plano da viagem** pede as datas e traz a prévia do plano (documentos primeiro, roteiro dia a dia, outras tarefas, reservas a fazer e custos previstos); **Criar viagem** grava tudo como uma viagem nova e fecha o rascunho. Precisa do backend (`apiUrl`).

Na tela inicial, **Família** (só para o administrador) guarda quem costuma viajar (nome, papel, data de nascimento e observações, sem número de documento), na tabela `viajantes`. É a base da montagem de viagem com IA (fase 3c), que calcula a idade de cada um na data da viagem para gerar as tarefas de documento certas. Só o administrador (`viagens_admin` no app_metadata) vê a tela e grava na tabela (regra `so_admin_grava`, com a função `viagens.e_admin()`); as demais contas do portal só leem (regra `quem_tem_acesso_le`), para o agente da 3c usar o perfil na conversa de qualquer membro. A conta só de leitura (Hermes) não a enxerga, e ela não entra no Exportar/Importar.

Na aba Roteiro, **Sugerir roteiro** pede ao Planejador uma proposta para cada dia vazio ou com até 2 atividades; **Adicionar ao roteiro** cria o dia ou completa o que já existe, sem apagar nada e sem repetir atividade.

Na aba Reservas, **Colar confirmação** recebe o texto de um e-mail de reserva: o backend lê com o modelo (sem gravar nada) e o portal abre um formulário editável, já apontando a reserva existente, o custo e a tarefa que a confirmação resolve. Valor em outra moeda aparece como lembrete, e o campo em reais fica para a família. Só grava ao clicar em **Gravar**. O texto vai para o provedor do modelo: apague dados de cartão antes de colar. Sem `apiUrl`, os botões não aparecem. Veja `docs/FUNCTIONALITIES.md` (Planejador de Viagens).
- **Roteiro em PDF:** o botão no topo da viagem baixa o roteiro gerado no backend (capa com as reservas e um dia por página, com códigos e contatos). A conta de leitura do Hermes pede o mesmo arquivo, inteiro ou de um dia. Também depende do `apiUrl`.

## Testar no Mac

Com o `config.js` do repositório (vazio), o site abre em modo demonstração, que salva só no navegador:

```bash
python3 -m http.server 8765 --bind 127.0.0.1 --directory viagens
```

Para testar contra o Supabase, monte uma cópia fora do repositório com um `config.js` preenchido (URL e chave pública do Supabase) e o `vendor/supabase.js` (de `frontend/node_modules/@supabase/supabase-js/dist/umd/supabase.js`).

Para testar o Planejador, ponha `apiUrl: 'http://127.0.0.1:8000'` nessa cópia e suba o backend liberando o endereço do portal local no CORS:

```bash
cd backend && VIAGENS_ORIGEM=http://localhost:8765 uv run main.py
```

Cada análise chama o modelo e a busca de verdade (alguns centavos) e conta no limite diário.

## Dados pessoais

Nada pessoal entra no repositório, que é público: os dados ficam só no Supabase. Arquivos de importação ficam fora do repositório ou em `viagens/privado/`, que está no `.gitignore`. As fotos em `fotos/` são de bancos livres, com crédito e licença mostrados no próprio site.

## Backup

Viagem sem foto de capa mostra um degradê com o nome do destino. As capas fixas ficam em `fotos/<viagem>/` (o campo Foto de capa aceita esse caminho ou um endereço de imagem).

O botão **Exportar** de cada viagem baixa um JSON completo. O mesmo arquivo pode ser reimportado (**Importar**) ou servir de modelo para a próxima viagem.

Os dois botões só aparecem para o administrador: a conta com `"viagens_admin": true` no `app_metadata`, campo que só o servidor altera. No SQL Editor:

```sql
update auth.users
set raw_app_meta_data = raw_app_meta_data || '{"viagens_admin": true}'::jsonb
where email = 'pessoa@exemplo.com';
```

Vale no próximo token (ao entrar de novo, ou em até 1 hora). É uma restrição só de interface: quem tem acesso ao portal continua vendo e editando tudo pelas telas, inclusive códigos de reserva. O arquivo exportado leva esses códigos: guarde-o como documento pessoal.
