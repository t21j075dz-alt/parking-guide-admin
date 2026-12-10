-- Private recording catalog; Google Drive stores the actual video.
create table public.parking_drive_recordings (
 id uuid primary key default gen_random_uuid(),
 owner_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
 google_account text not null check (length(google_account) between 1 and 200),
 facility_id text not null check (facility_id ~ '^[A-Za-z0-9_-]{1,100}$'),
 camera_id text not null check (camera_id ~ '^[A-Za-z0-9_-]{1,100}$'),
 drive_file_id text not null check (drive_file_id ~ '^[A-Za-z0-9_-]{1,200}$'),
 file_name text not null check (length(file_name) between 1 and 512),
 file_size bigint not null check (file_size > 0),
 sha256 text not null check (sha256 ~ '^[a-f0-9]{64}$'),
 captured_at timestamptz,
 created_at timestamptz not null default now(),
 unique (owner_id, google_account, facility_id, camera_id, sha256),
 unique (owner_id, google_account, drive_file_id)
);
alter table public.parking_drive_recordings enable row level security;
revoke all on table public.parking_drive_recordings from public, anon, authenticated;
grant select, insert, delete on public.parking_drive_recordings to authenticated;
create policy drive_recordings_read on public.parking_drive_recordings for select to authenticated
 using ((select auth.uid()) = owner_id and (select public.parking_admin_authorized()));
create policy drive_recordings_insert on public.parking_drive_recordings for insert to authenticated
 with check ((select auth.uid()) = owner_id and (select public.parking_admin_authorized()));
create policy drive_recordings_delete on public.parking_drive_recordings for delete to authenticated
 using ((select auth.uid()) = owner_id and (select public.parking_admin_authorized()));
