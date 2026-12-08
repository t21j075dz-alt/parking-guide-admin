create or replace function public.parking_admin_authorized() returns boolean language sql stable security invoker set search_path = '' as $$ select private.parking_is_operator() $$;
revoke all on function public.parking_admin_authorized() from public, anon;
grant execute on function public.parking_admin_authorized() to authenticated;
