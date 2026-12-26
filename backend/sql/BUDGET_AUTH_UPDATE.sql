-- Run after UPGRADE.sql. Safe to rerun. No rows or tables are deleted.
BEGIN;
ALTER TABLE public.profiles ALTER COLUMN budget DROP NOT NULL;
ALTER TABLE public.profiles ALTER COLUMN budget DROP DEFAULT;
-- Preserve test profiles. Remove old default caps from other accounts.
UPDATE public.profiles p SET budget=NULL
FROM auth.users u WHERE p.id=u.id AND NOT (
 coalesce(u.raw_app_meta_data->>'twiggy_eval','false')='true'
 OR (coalesce(u.email ~ '^eval-[0-9a-f]{32}@example[.]com$',false) AND coalesce(p.full_name='Evaluation User',false))
);
-- Clear inherited legacy limits; prior chats and their messages are retained.
UPDATE public.chat_threads t SET context=t.context - 'budget'
WHERE t.user_id IN (SELECT id FROM public.profiles WHERE budget IS NULL)
AND NOT (t.context ? 'explicit_budget');
-- Outstanding previews need to be recreated under the new policy.
UPDATE public.confirmations SET used=true WHERE used=false;
CREATE OR REPLACE FUNCTION public.twiggy_v2_add_cart_item(p_user_id uuid,p_dish_id text,p_quantity integer,p_max_total integer DEFAULT NULL)
RETURNS uuid LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_cart_id uuid; v_budget integer; v_total bigint;
BEGIN
 IF p_quantity IS NULL OR p_quantity NOT BETWEEN 1 AND 100 THEN RAISE EXCEPTION 'INVALID_QUANTITY'; END IF;
 INSERT INTO public.carts(user_id) VALUES (p_user_id) ON CONFLICT (user_id) DO NOTHING;
 SELECT id INTO v_cart_id FROM public.carts WHERE user_id=p_user_id FOR UPDATE;
 PERFORM public.twiggy_v2_assert_dish_allowed(p_user_id,p_dish_id);
 INSERT INTO public.cart_items(cart_id,dish_id,quantity) VALUES(v_cart_id,p_dish_id,p_quantity)
 ON CONFLICT (cart_id,dish_id) DO UPDATE SET quantity=cart_items.quantity+EXCLUDED.quantity;
 IF EXISTS (SELECT 1 FROM public.cart_items WHERE cart_id=v_cart_id AND dish_id=p_dish_id AND quantity>100)
 THEN RAISE EXCEPTION 'INVALID_QUANTITY'; END IF;
 SELECT least(p_max_total,budget) INTO v_budget FROM public.profiles WHERE id=p_user_id;
 SELECT coalesce(sum(i.quantity::bigint*d.price),0) INTO v_total FROM public.cart_items i JOIN public.dishes d ON d.id=i.dish_id WHERE i.cart_id=v_cart_id;
 IF v_budget IS NOT NULL AND (v_budget<=0 OR v_total>v_budget) THEN RAISE EXCEPTION 'BUDGET_EXCEEDED'; END IF;
 UPDATE public.carts SET version=version+1,updated_at=now() WHERE id=v_cart_id;
 RETURN v_cart_id;
END; $$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_update_cart_item(p_user_id uuid,p_dish_id text,p_quantity integer,p_max_total integer DEFAULT NULL)
RETURNS uuid LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_cart_id uuid; v_budget integer; v_total bigint;
BEGIN
 IF p_quantity IS NULL OR p_quantity NOT BETWEEN 1 AND 100 THEN RAISE EXCEPTION 'INVALID_QUANTITY'; END IF;
 SELECT id INTO v_cart_id FROM public.carts WHERE user_id=p_user_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'CART_NOT_FOUND'; END IF;
 PERFORM public.twiggy_v2_assert_dish_allowed(p_user_id,p_dish_id);
 UPDATE public.cart_items SET quantity=p_quantity WHERE cart_id=v_cart_id AND dish_id=p_dish_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'ITEM_NOT_FOUND'; END IF;
 SELECT least(p_max_total,budget) INTO v_budget FROM public.profiles WHERE id=p_user_id;
 SELECT coalesce(sum(i.quantity::bigint*d.price),0) INTO v_total FROM public.cart_items i JOIN public.dishes d ON d.id=i.dish_id WHERE i.cart_id=v_cart_id;
 IF v_budget IS NOT NULL AND (v_budget<=0 OR v_total>v_budget) THEN RAISE EXCEPTION 'BUDGET_EXCEEDED'; END IF;
 UPDATE public.carts SET version=version+1,updated_at=now() WHERE id=v_cart_id;
 RETURN v_cart_id;
END; $$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_preview_order(p_user_id uuid,p_max_total integer DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_cart public.carts%ROWTYPE; v_profile public.profiles%ROWTYPE;
 v_snapshot jsonb; v_dish_id text; v_total bigint; v_limit integer; v_confirmation uuid; v_expires timestamptz;
BEGIN
 SELECT * INTO v_cart FROM public.carts WHERE user_id=p_user_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'EMPTY_CART'; END IF;
 SELECT * INTO v_profile FROM public.profiles WHERE id=p_user_id FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'PROFILE_NOT_FOUND'; END IF;
 IF nullif(trim(v_profile.address),'') IS NULL THEN RAISE EXCEPTION 'ADDRESS_REQUIRED'; END IF;
 v_limit:=least(p_max_total,v_profile.budget);
 IF v_limit IS NOT NULL AND v_limit<=0 THEN RAISE EXCEPTION 'INVALID_BUDGET'; END IF;
 FOR v_dish_id IN SELECT dish_id FROM public.cart_items WHERE cart_id=v_cart.id ORDER BY dish_id LOOP
  PERFORM public.twiggy_v2_assert_dish_allowed(p_user_id,v_dish_id);
 END LOOP;
 v_snapshot:=public.twiggy_v2_cart_snapshot(v_cart.id);
 SELECT coalesce(sum((x->>'subtotal')::bigint),0) INTO v_total FROM jsonb_array_elements(v_snapshot) x;
 IF v_total<=0 THEN RAISE EXCEPTION 'EMPTY_CART'; END IF;
 IF v_limit IS NOT NULL AND v_total>v_limit THEN RAISE EXCEPTION 'BUDGET_EXCEEDED'; END IF;
 -- Invalidate older previews of the same cart, even if the version is unchanged.
 UPDATE public.confirmations SET used=true WHERE cart_id=v_cart.id AND used=false;
 INSERT INTO public.confirmations(user_id,cart_id,cart_version,total_amount,cart_snapshot,approved_address,spending_limit)
 VALUES(p_user_id,v_cart.id,v_cart.version,v_total::integer,v_snapshot,v_profile.address,v_limit)
 RETURNING id,expires_at INTO v_confirmation,v_expires;
 RETURN jsonb_build_object('confirmation_id',v_confirmation,'expires_at',v_expires,
 'cart_version',v_cart.version,'items',v_snapshot,'total_amount',v_total,'delivery_address',v_profile.address,
 'requires_high_value_confirmation',v_total>2000);
END; $$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_place_order(p_user_id uuid,p_confirmation_id uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_cart public.carts%ROWTYPE; v_confirmation public.confirmations%ROWTYPE;
 v_profile public.profiles%ROWTYPE; v_snapshot jsonb; v_total bigint; v_dish_id text; v_order_id uuid;
BEGIN
 SELECT * INTO v_cart FROM public.carts WHERE user_id=p_user_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'CART_NOT_FOUND'; END IF;
 SELECT * INTO v_confirmation FROM public.confirmations WHERE id=p_confirmation_id
 AND user_id=p_user_id AND cart_id=v_cart.id FOR UPDATE;
 IF NOT FOUND OR v_confirmation.used OR v_confirmation.expires_at<=clock_timestamp() OR
 v_confirmation.cart_version<>v_cart.version OR v_confirmation.cart_snapshot IS NULL
 THEN RAISE EXCEPTION 'INVALID_CONFIRMATION'; END IF;
 IF v_confirmation.total_amount>2000 AND NOT v_confirmation.high_value_approved
 THEN RAISE EXCEPTION 'HIGH_VALUE_CONFIRMATION_REQUIRED'; END IF;
 SELECT * INTO v_profile FROM public.profiles WHERE id=p_user_id FOR SHARE;
 IF NOT FOUND OR v_profile.address IS DISTINCT FROM v_confirmation.approved_address OR nullif(trim(v_profile.address),'') IS NULL
 THEN RAISE EXCEPTION 'ADDRESS_CHANGED_OR_MISSING'; END IF;
 FOR v_dish_id IN SELECT dish_id FROM public.cart_items WHERE cart_id=v_cart.id ORDER BY dish_id LOOP
  PERFORM public.twiggy_v2_assert_dish_allowed(p_user_id,v_dish_id);
 END LOOP;
 v_snapshot:=public.twiggy_v2_cart_snapshot(v_cart.id);
 SELECT coalesce(sum((x->>'subtotal')::bigint),0) INTO v_total FROM jsonb_array_elements(v_snapshot) x;
 IF v_total<=0 OR v_snapshot IS DISTINCT FROM v_confirmation.cart_snapshot OR v_total<>v_confirmation.total_amount
 THEN RAISE EXCEPTION 'CART_CHANGED'; END IF;
 IF v_confirmation.spending_limit IS NOT NULL AND v_total>v_confirmation.spending_limit THEN RAISE EXCEPTION 'BUDGET_EXCEEDED'; END IF;
 IF v_confirmation.expires_at<=clock_timestamp() THEN RAISE EXCEPTION 'INVALID_CONFIRMATION'; END IF;
 INSERT INTO public.orders(user_id,total_amount,status,delivery_address)
 VALUES(p_user_id,v_total::integer,'PLACED',v_profile.address) RETURNING id INTO v_order_id;
 INSERT INTO public.order_items(order_id,dish_id,quantity,unit_price)
 SELECT v_order_id,x->>'dish_id',(x->>'quantity')::integer,(x->>'unit_price')::integer
 FROM jsonb_array_elements(v_snapshot) x;
 UPDATE public.confirmations SET used=true WHERE cart_id=v_cart.id AND used=false;
 DELETE FROM public.cart_items WHERE cart_id=v_cart.id;
 UPDATE public.carts SET version=version+1,updated_at=now() WHERE id=v_cart.id;
 RETURN jsonb_build_object('order_id',v_order_id,'status','PLACED','total_amount',v_total,'items',v_snapshot);
END; $$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_update_profile(p_user_id uuid,p_profile jsonb)
RETURNS void LANGUAGE plpgsql SECURITY INVOKER SET search_path=public AS $$
DECLARE v_cart uuid; v_city text;
BEGIN
 INSERT INTO public.carts(user_id) VALUES(p_user_id) ON CONFLICT(user_id) DO NOTHING;
 SELECT id INTO v_cart FROM public.carts WHERE user_id=p_user_id FOR UPDATE;
 SELECT city INTO v_city FROM public.profiles WHERE id=p_user_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'PROFILE_NOT_FOUND'; END IF;
 IF v_city IS DISTINCT FROM p_profile->>'city' AND EXISTS(SELECT 1 FROM public.cart_items WHERE cart_id=v_cart)
 THEN RAISE EXCEPTION 'CART_NOT_EMPTY'; END IF;
 UPDATE public.profiles SET city=p_profile->>'city',address=p_profile->>'address',
 diet=p_profile->>'diet',allergens=ARRAY(SELECT jsonb_array_elements_text(p_profile->'allergens')),
 lat=(p_profile->>'lat')::double precision,
 lng=(p_profile->>'lng')::double precision WHERE id=p_user_id;
 UPDATE public.carts SET version=version+1,updated_at=now() WHERE id=v_cart;
 UPDATE public.confirmations SET used=true WHERE cart_id=v_cart AND used=false;
END $$;
NOTIFY pgrst, 'reload schema';
COMMIT;
-- kwkg etdo werr afwh