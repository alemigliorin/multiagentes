-- Portal de viagens da família: banco no Supabase.
-- Usa o mesmo projeto do Multiagentes, num schema próprio (viagens). Pode rodar de novo sem estragar nada.
--
-- Acesso: as contas do Supabase são compartilhadas entre os apps. Só entra no portal a conta que tem
-- "viagens" em app_metadata.apps (campo que só o servidor altera). Para dar acesso a alguém:
--   update auth.users
--   set raw_app_meta_data = raw_app_meta_data || '{"apps": ["viagens"]}'::jsonb
--   where email = 'pessoa@exemplo.com';
-- Isso substitui a lista: para manter outros apps, liste todos (por exemplo ["multiagentes", "viagens"]).
-- Administrador do portal (mostra Exportar e Importar e é o único que edita o perfil da família, viagens.viajantes):
--   update auth.users set raw_app_meta_data = raw_app_meta_data || '{"viagens_admin": true}'::jsonb
--   where email = 'pessoa@exemplo.com';
-- Depois: Project Settings > Data API > Exposed schemas: incluir "viagens" (uma vez).
-- Para um agente que só consulta (sem gravar nada), use "viagens-leitura" no lugar de "viagens":
-- veja o bloco "Leitura só" no fim deste arquivo.

create schema if not exists viagens;

create or replace function viagens.tem_acesso() returns boolean
language sql stable set search_path = '' as $$
  select coalesce((auth.jwt() -> 'app_metadata' -> 'apps') ? 'viagens', false);
$$;

create or replace function viagens.e_admin() returns boolean
language sql stable set search_path = '' as $$
  select viagens.tem_acesso() and coalesce((auth.jwt() -> 'app_metadata' ->> 'viagens_admin')::boolean, false);
$$;

-- Nome curto de cada pessoa, só para mostrar ("feito por ..."). Não dá acesso a nada.
create table if not exists viagens.membros (
  email text primary key,
  nome  text not null
);

create table if not exists viagens.viagens (
  id        uuid primary key default gen_random_uuid(),
  nome      text not null,
  destino   text,
  inicio    date,
  fim       date,
  resumo    text,
  capa      text,
  criado_em timestamptz not null default now()
);

create table if not exists viagens.tarefas (
  id        uuid primary key default gen_random_uuid(),
  viagem_id uuid not null references viagens.viagens on delete cascade,
  grupo     text,
  titulo    text not null,
  prazo     date,
  nota      text,
  feito     boolean not null default false,
  feito_em  date,
  feito_por text,
  ordem     int not null default 0
);

create table if not exists viagens.custos (
  id        uuid primary key default gen_random_uuid(),
  viagem_id uuid not null references viagens.viagens on delete cascade,
  item      text not null,
  minimo    numeric,
  maximo    numeric,
  pago      numeric,
  estimado  boolean not null default true,
  ordem     int not null default 0
);

create table if not exists viagens.reservas (
  id        uuid primary key default gen_random_uuid(),
  viagem_id uuid not null references viagens.viagens on delete cascade,
  tipo      text,
  titulo    text not null,
  situacao  text not null default 'a reservar',
  data      date,
  hora      text,
  codigo    text,
  contato   text,
  link      text,
  nota      text,
  ordem     int not null default 0
);

create table if not exists viagens.dias (
  id        uuid primary key default gen_random_uuid(),
  viagem_id uuid not null references viagens.viagens on delete cascade,
  data      date not null,
  titulo    text,
  local     text,
  dica      text
);

create table if not exists viagens.atividades (
  id        uuid primary key default gen_random_uuid(),
  viagem_id uuid not null references viagens.viagens on delete cascade,
  dia_id    uuid not null references viagens.dias on delete cascade,
  hora      text,
  texto     text not null,
  destaque  boolean not null default false,
  ordem     int not null default 0
);

create table if not exists viagens.fotos (
  id          uuid primary key default gen_random_uuid(),
  viagem_id   uuid not null references viagens.viagens on delete cascade,
  dia_id      uuid references viagens.dias on delete cascade,
  url         text not null,
  legenda     text,
  credito     text,
  credito_url text,
  ordem       int not null default 0
);

-- Propostas do Planejador de Viagens (revisão, checklist, confirmação colada, roteiro; no futuro, o Hermes).
-- A IA só propõe: cada proposta fica pendente até alguém aceitar (o portal grava o item em "dados") ou
-- descartar. As descartadas continuam aqui para o Planejador não sugerir de novo.
create table if not exists viagens.propostas (
  id           uuid primary key default gen_random_uuid(),
  viagem_id    uuid not null references viagens.viagens on delete cascade,
  origem       text not null,
  tipo         text not null default 'tarefa',
  titulo       text not null,
  detalhe      text,
  grupo        text,
  gravidade    text,
  prazo        date,
  fonte        text,
  confirmado   boolean not null default true,
  dados        jsonb not null default '{}'::jsonb,
  situacao     text not null default 'pendente' check (situacao in ('pendente', 'aceita', 'descartada')),
  criado_em    timestamptz not null default now(),
  criado_por   text,
  decidido_em  timestamptz,
  decidido_por text
);
create index if not exists propostas_viagem on viagens.propostas (viagem_id, situacao);

-- Perfil da família (3c): quem costuma viajar. Serve à montagem guiada para gerar as tarefas de
-- documento certas (validade do RG por idade, autorização de viagem de menor) sem perguntar tudo de novo.
-- Só data de nascimento e observações: nada de número de documento. Quem tem acesso ao portal lê
-- (o agente da 3c usa o perfil na conversa de qualquer membro); só o administrador cadastra e edita,
-- e só para ele o portal mostra a tela. Fica fora da conta de leitura (Hermes).
create table if not exists viagens.viajantes (
  id          uuid primary key default gen_random_uuid(),
  nome        text not null,
  papel       text,
  nascimento  date,
  observacoes text,
  ordem       int not null default 0,
  criado_em   timestamptz not null default now()
);

-- Montagem de viagem com IA (3c): o rascunho é compartilhado pela família; o esboço (jsonb) é o que o agente
-- condutor vai consolidando a cada mensagem. As mensagens guardam a conversa (quem escreveu e o que o agente
-- respondeu). Fora da conta de leitura (Hermes).
create table if not exists viagens.rascunhos (
  id            uuid primary key default gen_random_uuid(),
  titulo        text not null default 'Viagem nova',
  etapa         text not null default 'entender' check (etapa in ('entender', 'destino', 'esqueleto', 'detalhes')),
  esboco        jsonb not null default '{}'::jsonb,
  situacao      text not null default 'aberto' check (situacao in ('aberto', 'criado', 'arquivado')),
  viagem_id     uuid references viagens.viagens(id) on delete set null,
  criado_por    text,
  criado_em     timestamptz not null default now(),
  atualizado_em timestamptz not null default now()
);

create table if not exists viagens.mensagens (
  id          uuid primary key default gen_random_uuid(),
  rascunho_id uuid not null references viagens.rascunhos(id) on delete cascade,
  papel       text not null check (papel in ('familia', 'agente')),
  autor       text,
  texto       text not null,
  buscas      jsonb not null default '[]'::jsonb,
  criado_em   timestamptz not null default now()
);
create index if not exists mensagens_rascunho on viagens.mensagens (rascunho_id, criado_em);

-- Só a API autenticada enxerga o schema; as regras abaixo decidem o resto.
revoke all on schema viagens from anon;
grant usage on schema viagens to authenticated;
grant select on viagens.membros to authenticated;
grant execute on function viagens.tem_acesso() to authenticated;
grant execute on function viagens.e_admin() to authenticated;

alter table viagens.membros enable row level security;
drop policy if exists quem_tem_acesso_le on viagens.membros;
create policy quem_tem_acesso_le on viagens.membros for select to authenticated using (viagens.tem_acesso());

do $$
declare t text;
begin
  foreach t in array array['viagens','tarefas','custos','reservas','dias','atividades','fotos','propostas','rascunhos','mensagens'] loop
    execute format('grant select, insert, update, delete on viagens.%I to authenticated', t);
    execute format('alter table viagens.%I enable row level security', t);
    execute format('drop policy if exists quem_tem_acesso on viagens.%I', t);
    execute format('create policy quem_tem_acesso on viagens.%I for all to authenticated using (viagens.tem_acesso()) with check (viagens.tem_acesso())', t);
    begin
      execute format('alter publication supabase_realtime add table viagens.%I', t);
    exception when duplicate_object then null;
    end;
  end loop;
end $$;

-- Perfil da família: quem tem acesso lê; só o administrador grava.
grant select, insert, update, delete on viagens.viajantes to authenticated;
alter table viagens.viajantes enable row level security;
drop policy if exists quem_tem_acesso on viagens.viajantes;
drop policy if exists so_admin on viagens.viajantes;
drop policy if exists quem_tem_acesso_le on viagens.viajantes;
drop policy if exists so_admin_grava on viagens.viajantes;
create policy quem_tem_acesso_le on viagens.viajantes for select to authenticated using (viagens.tem_acesso());
create policy so_admin_grava on viagens.viajantes for all to authenticated using (viagens.e_admin()) with check (viagens.e_admin());
do $$ begin
  alter publication supabase_realtime add table viagens.viajantes;
exception when duplicate_object then null;
end $$;

-- Fotos enviadas pelo celular: bucket público com nomes aleatórios (quem tem o endereço vê a foto);
-- só quem tem acesso ao portal envia ou apaga.
insert into storage.buckets (id, name, public) values ('viagens-fotos', 'viagens-fotos', true)
on conflict (id) do nothing;

drop policy if exists viagens_fotos_envio on storage.objects;
create policy viagens_fotos_envio on storage.objects for insert to authenticated
  with check (bucket_id = 'viagens-fotos' and viagens.tem_acesso());
drop policy if exists viagens_fotos_apaga on storage.objects;
create policy viagens_fotos_apaga on storage.objects for delete to authenticated
  using (bucket_id = 'viagens-fotos' and viagens.tem_acesso());

-- Leitura só, para agentes (por exemplo, o Hermes no WhatsApp consultando o roteiro do dia).
-- Conta com "viagens-leitura" em app_metadata.apps (e sem "viagens") lê viagens, dias, atividades,
-- reservas e tarefas (lembretes e pendências), e não grava nada: as regras "quem_tem_acesso" acima
-- continuam exigindo "viagens" para inserir, alterar ou apagar. Custos, membros e fotos ficam de fora.
create or replace function viagens.so_leitura() returns boolean
language sql stable set search_path = '' as $$
  select coalesce((auth.jwt() -> 'app_metadata' -> 'apps') ? 'viagens-leitura', false);
$$;
grant execute on function viagens.so_leitura() to authenticated;

do $$
declare t text;
begin
  foreach t in array array['viagens','dias','atividades','reservas','tarefas'] loop
    execute format('drop policy if exists so_leitura on viagens.%I', t);
    execute format('create policy so_leitura on viagens.%I for select to authenticated using (viagens.so_leitura())', t);
  end loop;
end $$;
