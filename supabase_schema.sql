-- TAARAA OS Unified Supabase Postgres Schema & Storage Setup
-- Run this in Supabase SQL Editor (Project: merscfrtbbufafegohcl). Safe to re-run.
-- Mirrors all interconnected stakeholder modules, workflows, proofs, users, wallet ledger, and audit events.
--
-- Access model: the Flask server talks to Supabase with the SECRET (service_role) key,
-- which bypasses RLS. Browsers / the publishable key may only READ public bucket files.

-- =====================================================================
-- 1. Storage bucket "TaaraOS"
-- =====================================================================
insert into storage.buckets (id, name, public)
values ('TaaraOS', 'TaaraOS', true)
on conflict (id) do update set public = true;

-- Anyone may read (public bucket). Writes go through the server's service_role key only.
-- (The previous "public insert/update/delete" policies let anyone holding the publishable
--  key overwrite or delete every file in the bucket.)
drop policy if exists "TaaraOS public select" on storage.objects;
create policy "TaaraOS public select" on storage.objects
  for select using (bucket_id = 'TaaraOS');

drop policy if exists "TaaraOS public insert" on storage.objects;
drop policy if exists "TaaraOS public update" on storage.objects;
drop policy if exists "TaaraOS public delete" on storage.objects;

-- =====================================================================
-- 2. app_documents: the JSON document store app.py reads/writes
--    (workspace, campaigns, board workflow, app state, signals, ...)
--    With a valid secret key the app fetches ALL documents it needs in one
--    PostgREST query (path=in.(...)) instead of one HTTP GET per bucket file.
-- =====================================================================
create table if not exists public.app_documents (
  path text primary key,
  data jsonb not null default '{}'::jsonb,
  version bigint not null default 1,
  updated_at timestamptz not null default now()
);
alter table public.app_documents add column if not exists version bigint not null default 1;
alter table public.app_documents add column if not exists updated_at timestamptz not null default now();
create index if not exists idx_app_documents_updated on public.app_documents (updated_at desc);

-- Bump version + updated_at on every change so the app's cache can detect remote edits.
create or replace function public.app_documents_touch() returns trigger
language plpgsql as $$
begin
  if tg_op = 'UPDATE' then
    new.version := coalesce(old.version, 0) + 1;
  end if;
  new.updated_at := now();
  return new;
end $$;

drop trigger if exists trg_app_documents_touch on public.app_documents;
create trigger trg_app_documents_touch
  before insert or update on public.app_documents
  for each row execute function public.app_documents_touch();

-- Campaigns as rows, straight from the campaigns document, for SQL querying / reporting:
--   select * from public.taaraa_campaigns_v where status = 'Live' order by updated_at desc;
create or replace view public.taaraa_campaigns_v
with (security_invoker = true) as
select
  c->>'id'                          as campaign_id,
  c->>'jobCode'                     as job_code,
  c->>'name'                        as campaign_name,
  c->>'brand'                       as brand_name,
  c->>'location'                    as location,
  c->>'channel'                     as channel,
  c->>'status'                      as status,
  c->>'stakeholderStatus'           as stakeholder_status,
  coalesce((c->>'paid')::boolean, false) as paid,
  c->>'start'                       as start_date,
  c->>'end'                         as end_date,
  c->>'budget'                      as budget,
  c->>'creativeUrl'                 as creative_url,
  c->'stakeholderRoles'             as stakeholder_roles,
  nullif(c->>'updatedAt', '')       as updated_at,
  c                                 as campaign_json
from public.app_documents d
cross join lateral jsonb_array_elements(
  case when jsonb_typeof(d.data) = 'array' then d.data else '[]'::jsonb end
) as c
where d.path = 'json_db/campaigns.json';

-- =====================================================================
-- 3. Interconnected 5-Stage Board Workflows (Fabricator -> Printer -> Logistics -> Installer -> Proof Runner)
-- =====================================================================
create table if not exists public.taaraa_board_workflows (
  campaign_id text primary key,
  job_code text not null default '',
  campaign_name text not null default '',
  brand_name text not null default '',
  progress integer not null default 0,
  active_role text not null default 'fabricator',
  status text not null default 'Scheduled',
  steps_json jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);
-- Campaign lookups by stage / status / recency
create index if not exists idx_taaraa_wf_active_role on public.taaraa_board_workflows (active_role, updated_at desc);
create index if not exists idx_taaraa_wf_status on public.taaraa_board_workflows (status, updated_at desc);
create index if not exists idx_taaraa_wf_job_code on public.taaraa_board_workflows (job_code);

-- =====================================================================
-- 4. Stakeholder Profiles & Module Workspaces
-- =====================================================================
create table if not exists public.taaraa_stakeholders (
  role text primary key,
  business_name text not null default '',
  nizam_id text not null default '',
  wallet_balance numeric(12, 2) not null default 0,
  profile_json jsonb not null default '{}'::jsonb,
  jobs_json jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

-- =====================================================================
-- 5. Registered Stakeholder Accounts
-- =====================================================================
create table if not exists public.taaraa_stakeholder_users (
  email text primary key,
  password_hash text not null,
  role text not null,
  label text not null default '',
  business_name text not null default '',
  nizam_id text not null default '',
  mobile text not null default '',
  address text not null default '',
  pincode text not null default '',
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);
create index if not exists idx_taaraa_users_role on public.taaraa_stakeholder_users (role);

-- =====================================================================
-- 6. Verified Dual Proofs across all 5 Modules
-- =====================================================================
create table if not exists public.taaraa_proofs (
  id text primary key,
  role text not null,
  slot integer not null default 1,
  campaign_id text not null default '',
  job_code text not null default '',
  image_url text not null default '',
  is_supabase boolean not null default true,
  note text not null default '',
  created_at timestamptz not null default now()
);
create index if not exists idx_taaraa_proofs_campaign_role on public.taaraa_proofs (campaign_id, role);
create index if not exists idx_taaraa_proofs_created on public.taaraa_proofs (created_at desc);

-- =====================================================================
-- 7. Cross-Module Wallet Transactions & Settlements
-- =====================================================================
create table if not exists public.taaraa_wallet_transactions (
  id text primary key,
  role text not null,
  tx_type text not null default 'credit',
  amount numeric(12, 2) not null default 0,
  balance_after numeric(12, 2),
  job_code text not null default '',
  note text not null default '',
  status text not null default 'Completed',
  created_at timestamptz not null default now()
);
create index if not exists idx_taaraa_wallet_role_created on public.taaraa_wallet_transactions (role, created_at desc);

-- =====================================================================
-- 8. Proof Runner & Field Issue Reports
-- =====================================================================
create table if not exists public.taaraa_issue_reports (
  id text primary key,
  role text not null default 'proof-runner',
  campaign_id text not null default '',
  job_code text not null default '',
  asset_code text not null default '',
  issue_type text not null default '',
  description text not null default '',
  photo_url text not null default '',
  payout_amount numeric(12, 2) not null default 0,
  reported_by text not null default '',
  status text not null default 'Reported',
  created_at timestamptz not null default now()
);
create index if not exists idx_taaraa_issues_campaign on public.taaraa_issue_reports (campaign_id, created_at desc);

-- =====================================================================
-- 9. Unified Cross-Module Audit & Handoff Event Stream
-- =====================================================================
create table if not exists public.taaraa_workflow_events (
  id text primary key,
  event_type text not null,
  role text,
  campaign_id text,
  job_code text,
  brand text,
  details_json jsonb not null default '{}'::jsonb,
  created_at timestamptz not null default now()
);
create index if not exists idx_taaraa_events_created on public.taaraa_workflow_events (created_at desc);
create index if not exists idx_taaraa_events_campaign on public.taaraa_workflow_events (campaign_id, created_at desc);

-- =====================================================================
-- 10. Lock down: RLS on, no anon/authenticated access. service_role (the server) bypasses RLS.
-- =====================================================================
do $$
declare t text;
begin
  foreach t in array array[
    'app_documents', 'taaraa_board_workflows', 'taaraa_stakeholders', 'taaraa_stakeholder_users',
    'taaraa_proofs', 'taaraa_wallet_transactions', 'taaraa_issue_reports', 'taaraa_workflow_events'
  ] loop
    execute format('alter table public.%I enable row level security', t);
    execute format('revoke all on public.%I from anon, authenticated', t);
    execute format('grant all on public.%I to service_role', t);
  end loop;
end $$;
revoke all on public.taaraa_campaigns_v from anon, authenticated;
grant select on public.taaraa_campaigns_v to service_role;

-- Refresh PostgREST so new tables/views are visible to the API immediately.
notify pgrst, 'reload schema';
