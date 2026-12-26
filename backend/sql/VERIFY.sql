SELECT
 (SELECT count(*) FROM public.restaurants) AS restaurants,
 (SELECT count(*) FROM public.dishes) AS dishes,
 (SELECT count(*) FROM public.dishes WHERE cardinality(allergens)>0) AS with_allergens,
 (SELECT count(*) FROM public.dishes WHERE cardinality(allergens)=0) AS without_allergens,
 (SELECT count(*) FROM public.dishes WHERE allergens IS NULL) AS null_allergens,
 (SELECT count(*) FROM information_schema.tables WHERE table_schema='public'
  AND table_name IN ('profiles','restaurants','dishes','carts','cart_items','orders','order_items','confirmations')) AS core_tables,
 (SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
  WHERE n.nspname='public' AND c.relrowsecurity AND c.relname IN
  ('profiles','restaurants','dishes','carts','cart_items','orders','order_items','confirmations')) AS rls_enabled_tables,
 (SELECT count(DISTINCT p.proname) FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
  WHERE n.nspname='public' AND p.proname IN ('twiggy_v2_add_cart_item','twiggy_v2_update_cart_item','twiggy_v2_remove_cart_item','twiggy_v2_clear_cart','twiggy_v2_view_cart',
  'twiggy_v2_preview_order','twiggy_v2_approve_high_value_order','twiggy_v2_place_order','twiggy_v2_advance_order_status','twiggy_v2_track_order','twiggy_v2_cancel_order','twiggy_v2_update_profile')) AS rpc_functions;
