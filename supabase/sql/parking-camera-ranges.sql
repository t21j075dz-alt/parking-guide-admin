-- Keep the editable map private. Rebuild public geometry and the allowed
-- (space, source) pairs in the SAME transaction as a map edit.
alter table public.parking_live_status add column if not exists camera_id text;

create table public.parking_guide_layouts (
  facility_id text primary key,
  map_id text not null references public.parking_layouts(facility_id) on delete cascade,
  layout_data jsonb not null,
  allowed jsonb not null,
  updated_at timestamptz not null
);
alter table public.parking_guide_layouts enable row level security;
revoke all on public.parking_guide_layouts from public,anon,authenticated;
grant select on public.parking_guide_layouts to anon;
grant select,insert,update,delete on public.parking_guide_layouts to authenticated;
create policy "operator maintains guide" on public.parking_guide_layouts
  for all to authenticated using ((select private.parking_is_operator()))
  with check ((select private.parking_is_operator()));
create policy "published guide" on public.parking_guide_layouts
  for select to anon using (
    exists (select 1 from public.parking_live_visibility v
      where v.facility_id=parking_guide_layouts.facility_id and v.is_published)
  );

-- Opening hours and verified access restrictions remain available when
-- live sharing is off. No map objects are stored in the fallback.
create table public.parking_guide_metadata (
  facility_id text primary key references public.parking_guide_layouts(facility_id) on delete cascade,
  info jsonb not null, updated_at timestamptz not null
);
alter table public.parking_guide_metadata enable row level security;
revoke all on public.parking_guide_metadata from public,anon,authenticated;
grant select on public.parking_guide_metadata to anon;
grant select,insert,update,delete on public.parking_guide_metadata to authenticated;
create policy "guide metadata read" on public.parking_guide_metadata for select to anon using (true);
create policy "operator maintains metadata" on public.parking_guide_metadata for all to authenticated
  using ((select private.parking_is_operator())) with check ((select private.parking_is_operator()));
create view public.parking_user_layouts with (security_invoker=true) as
  select m.facility_id,coalesce(g.layout_data,m.info) layout_data,m.updated_at
  from public.parking_guide_metadata m left join public.parking_guide_layouts g using(facility_id);
revoke all on public.parking_user_layouts from public,anon,authenticated;
grant select on public.parking_user_layouts to anon;
create index parking_guide_map_idx on public.parking_guide_layouts(map_id);
create function private.project_parking_map(map_key text, document jsonb, modified timestamptz)
returns void language plpgsql security invoker set search_path = '' as $$
declare
  destination text;
  permission_map jsonb;
  shapes jsonb;
begin
  -- The home recording and live feed share positioning but never share status.
  if map_key='home-video-demo-001' then return; end if;
  foreach destination in array (case when map_key='home-test-001'
    then array[map_key,'home-video-demo-001'] else array[map_key] end)
  loop
    with pairs as (
      select distinct s->>'uid' uid, c->>'id' camera
      from jsonb_array_elements(document->'objects') s
      cross join jsonb_array_elements(document->'cameraRanges') c
      where s->>'objectType'='parkingSpace' and s->>'uid' <> ''
        and s->>'cameraCoverage' is distinct from 'outside'
        and s->>'status' is distinct from 'unavailable'
        and c->'enabled'='true'::jsonb and c->>'id' ~ '^[A-Za-z0-9_-]{1,64}$'
        and jsonb_typeof(c->'spaces')='array' and (c->'spaces') ? (s->>'uid')
        and (map_key <> 'home-test-001' or
          ((destination='home-video-demo-001') = (c->>'id' in ('home-video-camera-01','home-video-demo-camera'))))
    ), grouped as (select uid,jsonb_agg(camera order by camera) cameras from pairs group by uid)
    select coalesce(jsonb_object_agg(uid,cameras),'{}'::jsonb) into permission_map from grouped;

    select coalesce(jsonb_agg(case when item->>'objectType'='parkingSpace'
      then (item - 'cameraCoverage') || '{"status":"unknown"}'::jsonb else item end order by n),'[]'::jsonb)
    into shapes from jsonb_array_elements(document->'objects') with ordinality as t(item,n)
    where item->>'objectType'<>'parkingSpace' or permission_map ? (item->>'uid');

    insert into public.parking_guide_layouts(facility_id,map_id,layout_data,allowed,updated_at)
    values(destination,map_key,(document - 'cameraRanges' - 'background' - 'objects') ||
      jsonb_build_object('facilityId',destination,'objects',shapes,'cameraOnly',true),permission_map,modified)
    on conflict (facility_id) do update set map_id=excluded.map_id,layout_data=excluded.layout_data,
      allowed=excluded.allowed,updated_at=excluded.updated_at;
    insert into public.parking_guide_metadata(facility_id,info,updated_at)
    values(destination,jsonb_strip_nulls(jsonb_build_object(
      'facilityId',destination,'cameraOnly',true,'objects','[]'::jsonb,
      'operations',document->'operations','destinations',document->'destinations',
      'safetyAdvisories',document->'safetyAdvisories','facilityIdentityKey',document->'facilityIdentityKey'
    )),modified)
    on conflict (facility_id) do update set info=excluded.info,updated_at=excluded.updated_at;
  end loop;
end $$;
revoke all on function private.project_parking_map(text,jsonb,timestamptz) from public,anon;
grant execute on function private.project_parking_map(text,jsonb,timestamptz) to authenticated;
-- Map operators can manage the visibility switch for a newly mapped site.
-- Ingest rights still require separate live membership.
grant insert (facility_id,is_published) on public.parking_live_visibility to authenticated;
create policy "operators initialize visibility" on public.parking_live_visibility for insert to authenticated
  with check (not is_published and (select private.parking_is_operator()));
alter policy "live visibility member read" on public.parking_live_visibility using (
  is_published or (select private.parking_is_operator()) or exists (
    select 1 from public.parking_live_access a where a.facility_id=parking_live_visibility.facility_id
    and a.member_id=(select auth.uid())));
alter policy "live visibility member update" on public.parking_live_visibility using (
  (select private.parking_is_operator()) or exists (
    select 1 from public.parking_live_access a where a.facility_id=parking_live_visibility.facility_id
    and a.member_id=(select auth.uid()))) with check (
  (select private.parking_is_operator()) or exists (
    select 1 from public.parking_live_access a where a.facility_id=parking_live_visibility.facility_id
    and a.member_id=(select auth.uid())));
create function private.refresh_parking_guide() returns trigger
language plpgsql security invoker set search_path = '' as $$
begin
  if new.facility_id <> 'home-video-demo-001' then
    insert into public.parking_live_visibility(facility_id,is_published)
      values(new.facility_id,false) on conflict do nothing;
  end if;
  perform private.project_parking_map(new.facility_id,new.layout_data,new.updated_at);
  return new;
end $$;
revoke all on function private.refresh_parking_guide() from public,anon;
create trigger project_guide after insert or update of layout_data on public.parking_layouts
  for each row execute function private.refresh_parking_guide();
select private.project_parking_map(facility_id,layout_data,updated_at) from public.parking_layouts;

drop policy "parking layouts public read" on public.parking_layouts;
create policy "operators read original maps" on public.parking_layouts for select to authenticated
  using ((select private.parking_is_operator()));
revoke select on public.parking_layouts from anon;
drop policy "live published read" on public.parking_live_status;
create policy "assigned recent reports" on public.parking_live_status for select to anon using (
  checked_at between now()-interval '20 seconds' and now()+interval '5 seconds'
  and ((source='recorded_video_demo')=(facility_id in ('home-video-demo-001','nikko-test-001')))
  and exists(select 1 from public.parking_guide_layouts g
    where g.facility_id=parking_live_status.facility_id
      and (g.allowed -> parking_live_status.space_uid) ? parking_live_status.camera_id)
);
-- A full frame cannot be clipped safely from parking-space map coordinates.
drop policy "camera_public_view" on public.parking_camera_public;
revoke select on public.parking_camera_public from anon;
notify pgrst,'reload schema';
