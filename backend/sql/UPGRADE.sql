BEGIN;
-- Fresh installation or existing Twiggy schema. No tables or rows are dropped.

CREATE TABLE IF NOT EXISTS public.restaurants (
 id text PRIMARY KEY, name text NOT NULL, city text NOT NULL, cuisine text NOT NULL,
 description text, lat double precision, lng double precision, rating numeric(2,1),
 open_hours text, is_open boolean NOT NULL, price_band integer
);
CREATE TABLE IF NOT EXISTS public.dishes (
 id text PRIMARY KEY, restaurant_id text NOT NULL REFERENCES public.restaurants(id),
 name text NOT NULL, veg_type text NOT NULL, jain_friendly boolean NOT NULL,
 spice_level integer, allergens text[] NOT NULL DEFAULT '{}',
 price integer NOT NULL CHECK (price > 0), prep_minutes integer, rating numeric(2,1)
);
CREATE TABLE IF NOT EXISTS public.profiles (
 id uuid PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE, full_name text,
 city text NOT NULL, address text, lat double precision, lng double precision,
 diet text NOT NULL CHECK (diet IN ('veg','nonveg','jain','eggetarian')),
 allergens text[] NOT NULL DEFAULT '{}', budget integer NOT NULL DEFAULT 500 CHECK (budget > 0),
 created_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.carts (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 user_id uuid NOT NULL UNIQUE REFERENCES public.profiles(id) ON DELETE CASCADE,
 version integer NOT NULL DEFAULT 1, updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.cart_items (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
 cart_id uuid NOT NULL REFERENCES public.carts(id) ON DELETE CASCADE,
 dish_id text NOT NULL REFERENCES public.dishes(id),
 quantity integer NOT NULL CHECK (quantity > 0), UNIQUE (cart_id,dish_id)
);
CREATE TABLE IF NOT EXISTS public.orders (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES public.profiles(id),
 total_amount integer NOT NULL CHECK (total_amount > 0),
 status text NOT NULL DEFAULT 'PLACED' CHECK (status IN ('PLACED','ACCEPTED','PREPARING','OUT_FOR_DELIVERY','DELIVERED','CANCELLED')),
 delivery_address text NOT NULL, created_at timestamptz DEFAULT now(), updated_at timestamptz DEFAULT now()
);
CREATE TABLE IF NOT EXISTS public.order_items (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), order_id uuid NOT NULL REFERENCES public.orders(id),
 dish_id text NOT NULL REFERENCES public.dishes(id), quantity integer NOT NULL CHECK (quantity > 0),
 unit_price integer NOT NULL CHECK (unit_price > 0)
);
CREATE TABLE IF NOT EXISTS public.confirmations (
 id uuid PRIMARY KEY DEFAULT gen_random_uuid(), user_id uuid NOT NULL REFERENCES public.profiles(id),
 cart_id uuid NOT NULL REFERENCES public.carts(id), cart_version integer NOT NULL,
 total_amount integer NOT NULL CHECK (total_amount > 0),
 expires_at timestamptz NOT NULL DEFAULT (now() + interval '5 minutes'),
 used boolean NOT NULL DEFAULT false, created_at timestamptz DEFAULT now()
);
-- New metadata for binding approval to an exact preview and high-value approval.
ALTER TABLE public.confirmations ADD COLUMN IF NOT EXISTS cart_snapshot jsonb;
ALTER TABLE public.confirmations ADD COLUMN IF NOT EXISTS approved_address text;
ALTER TABLE public.confirmations ADD COLUMN IF NOT EXISTS spending_limit integer;
ALTER TABLE public.confirmations ADD COLUMN IF NOT EXISTS high_value_approved boolean NOT NULL DEFAULT false;
CREATE INDEX IF NOT EXISTS idx_restaurants_city ON public.restaurants(city);
CREATE INDEX IF NOT EXISTS idx_dishes_restaurant ON public.dishes(restaurant_id);
CREATE INDEX IF NOT EXISTS idx_orders_user ON public.orders(user_id,created_at DESC);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON public.order_items(order_id);
CREATE INDEX IF NOT EXISTS idx_confirmations_cart ON public.confirmations(cart_id);
ALTER TABLE public.restaurants ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.dishes ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.carts ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.cart_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.order_items ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.confirmations ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.restaurants,public.dishes,public.profiles,public.carts,public.cart_items,
 public.orders,public.order_items,public.confirmations FROM PUBLIC,anon,authenticated;
GRANT SELECT ON public.profiles TO authenticated;
GRANT ALL ON public.restaurants,public.dishes,public.profiles,public.carts,public.cart_items,
 public.orders,public.order_items,public.confirmations TO service_role;
DROP POLICY IF EXISTS "Users can read own profile" ON public.profiles;
CREATE POLICY "Users can read own profile" ON public.profiles FOR SELECT TO authenticated USING (auth.uid() = id);


ALTER TABLE public.carts ADD COLUMN IF NOT EXISTS version integer NOT NULL DEFAULT 1;
ALTER TABLE public.carts ADD COLUMN IF NOT EXISTS updated_at timestamptz DEFAULT now();
UPDATE public.carts SET version=1 WHERE version IS NULL;
ALTER TABLE public.carts ALTER COLUMN version SET DEFAULT 1;
ALTER TABLE public.carts ALTER COLUMN version SET NOT NULL;
UPDATE public.carts SET updated_at=now() WHERE updated_at IS NULL;
ALTER TABLE public.orders ADD COLUMN IF NOT EXISTS updated_at timestamptz DEFAULT now();
CREATE UNIQUE INDEX IF NOT EXISTS twiggy_carts_user_unique ON public.carts(user_id);
CREATE UNIQUE INDEX IF NOT EXISTS twiggy_cart_items_unique ON public.cart_items(cart_id,dish_id);
CREATE TABLE IF NOT EXISTS public.chat_threads (
 user_id uuid NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
 id uuid NOT NULL, title text NOT NULL, messages jsonb NOT NULL DEFAULT '[]',
 context jsonb NOT NULL DEFAULT '{}', updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(user_id,id)
);
CREATE INDEX IF NOT EXISTS twiggy_chat_user_time ON public.chat_threads(user_id,updated_at DESC);
ALTER TABLE public.chat_threads ENABLE ROW LEVEL SECURITY;
REVOKE ALL ON public.chat_threads FROM PUBLIC,anon,authenticated;
GRANT ALL ON public.chat_threads TO service_role;


-- Normalize plural variants, separators and common aliases used in user profiles.
CREATE OR REPLACE FUNCTION public.twiggy_v2_canonical_allergen(p_value text)
RETURNS text LANGUAGE sql IMMUTABLE STRICT SECURITY INVOKER SET search_path = public
AS $$
 SELECT CASE regexp_replace(lower(trim(p_value)), '[^a-z0-9]', '', 'g')
  WHEN 'peanuts' THEN 'peanut' WHEN 'groundnut' THEN 'peanut' WHEN 'groundnuts' THEN 'peanut'
  WHEN 'treenuts' THEN 'treenut' WHEN 'nuts' THEN 'treenut'
  WHEN 'milk' THEN 'dairy' WHEN 'milkproducts' THEN 'dairy'
  WHEN 'eggs' THEN 'egg' WHEN 'soya' THEN 'soy' WHEN 'soybean' THEN 'soy' WHEN 'soybeans' THEN 'soy'
  WHEN 'shrimps' THEN 'shellfish' WHEN 'prawns' THEN 'shellfish' WHEN 'prawn' THEN 'shellfish' WHEN 'shrimp' THEN 'shellfish'
  WHEN 'wheat' THEN 'gluten'
  ELSE regexp_replace(lower(trim(p_value)), '[^a-z0-9]', '', 'g') END;
$$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_assert_dish_allowed(p_user_id uuid, p_dish_id text)
RETURNS void LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_profile public.profiles%ROWTYPE; v_dish public.dishes%ROWTYPE; v_rest public.restaurants%ROWTYPE;
BEGIN
 SELECT * INTO v_profile FROM public.profiles WHERE id=p_user_id FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'PROFILE_NOT_FOUND'; END IF;
 SELECT * INTO v_dish FROM public.dishes WHERE id=p_dish_id FOR SHARE;
 IF NOT FOUND THEN RAISE EXCEPTION 'DISH_NOT_FOUND'; END IF;
 SELECT * INTO v_rest FROM public.restaurants WHERE id=v_dish.restaurant_id FOR SHARE;
 IF NOT FOUND OR v_rest.is_open IS DISTINCT FROM true THEN RAISE EXCEPTION 'RESTAURANT_CLOSED'; END IF;
 IF lower(trim(v_rest.city)) <> lower(trim(v_profile.city)) THEN RAISE EXCEPTION 'WRONG_CITY'; END IF;
 IF v_dish.veg_type NOT IN ('veg','egg','nonveg') OR
    (v_profile.diet='veg' AND v_dish.veg_type <> 'veg') OR
    (v_profile.diet='jain' AND (v_dish.veg_type <> 'veg' OR v_dish.jain_friendly IS DISTINCT FROM true)) OR
    (v_profile.diet='eggetarian' AND v_dish.veg_type NOT IN ('veg','egg'))
 THEN RAISE EXCEPTION 'DIET_VIOLATION'; END IF;
 IF v_dish.allergens IS NULL OR v_profile.allergens IS NULL OR
    array_position(v_dish.allergens,NULL) IS NOT NULL OR array_position(v_profile.allergens,NULL) IS NOT NULL
 THEN RAISE EXCEPTION 'UNKNOWN_ALLERGENS'; END IF;
 IF EXISTS (
   SELECT 1 FROM unnest(v_profile.allergens) AS a(value)
   CROSS JOIN unnest(v_dish.allergens) AS b(value)
   WHERE public.twiggy_v2_canonical_allergen(a.value)=public.twiggy_v2_canonical_allergen(b.value)
      OR (lower(trim(a.value))='nuts' AND public.twiggy_v2_canonical_allergen(b.value) IN ('treenut','peanut'))
 ) THEN RAISE EXCEPTION 'ALLERGEN_VIOLATION'; END IF;
END; $$;

-- All cart writers lock the cart first and increment its version on a real change.
-- Signature stays compatible with the twiggy_v2_add_cart_item RPC already in your project.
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
 SELECT coalesce(p_max_total,budget) INTO v_budget FROM public.profiles WHERE id=p_user_id;
 SELECT coalesce(sum(i.quantity::bigint*d.price),0) INTO v_total FROM public.cart_items i JOIN public.dishes d ON d.id=i.dish_id WHERE i.cart_id=v_cart_id;
 IF v_budget IS NULL OR v_budget<=0 OR v_total>v_budget THEN RAISE EXCEPTION 'BUDGET_EXCEEDED'; END IF;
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
 SELECT coalesce(p_max_total,budget) INTO v_budget FROM public.profiles WHERE id=p_user_id;
 SELECT coalesce(sum(i.quantity::bigint*d.price),0) INTO v_total FROM public.cart_items i JOIN public.dishes d ON d.id=i.dish_id WHERE i.cart_id=v_cart_id;
 IF v_budget IS NULL OR v_budget<=0 OR v_total>v_budget THEN RAISE EXCEPTION 'BUDGET_EXCEEDED'; END IF;
 UPDATE public.carts SET version=version+1,updated_at=now() WHERE id=v_cart_id;
 RETURN v_cart_id;
END; $$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_remove_cart_item(p_user_id uuid,p_dish_id text)
RETURNS uuid LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_cart_id uuid;
BEGIN
 SELECT id INTO v_cart_id FROM public.carts WHERE user_id=p_user_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'CART_NOT_FOUND'; END IF;
 DELETE FROM public.cart_items WHERE cart_id=v_cart_id AND dish_id=p_dish_id;
 IF NOT FOUND THEN RAISE EXCEPTION 'ITEM_NOT_FOUND'; END IF;
 UPDATE public.carts SET version=version+1,updated_at=now() WHERE id=v_cart_id;
 RETURN v_cart_id;
END; $$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_clear_cart(p_user_id uuid)
RETURNS uuid LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_cart_id uuid;
BEGIN
 SELECT id INTO v_cart_id FROM public.carts WHERE user_id=p_user_id FOR UPDATE;
 IF NOT FOUND THEN RETURN NULL; END IF;
 DELETE FROM public.cart_items WHERE cart_id=v_cart_id;
 IF FOUND THEN UPDATE public.carts SET version=version+1,updated_at=now() WHERE id=v_cart_id; END IF;
 RETURN v_cart_id;
END; $$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_cart_snapshot(p_cart_id uuid)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public AS $$
 SELECT coalesce(jsonb_agg(jsonb_build_object(
 'dish_id',d.id,'name',d.name,'restaurant_id',d.restaurant_id,
 'quantity',i.quantity,'unit_price',d.price,'subtotal',i.quantity::bigint*d.price
 ) ORDER BY d.id),'[]'::jsonb)
 FROM public.cart_items i JOIN public.dishes d ON d.id=i.dish_id WHERE i.cart_id=p_cart_id;
$$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_view_cart(p_user_id uuid)
RETURNS jsonb LANGUAGE sql STABLE SECURITY INVOKER SET search_path = public AS $$
 SELECT coalesce((
 SELECT jsonb_build_object('cart_id',c.id,'version',c.version,'items',s.items,
 'total_amount',coalesce((SELECT sum((x->>'subtotal')::bigint) FROM jsonb_array_elements(s.items) x),0))
 FROM public.carts c CROSS JOIN LATERAL (SELECT public.twiggy_v2_cart_snapshot(c.id) AS items) s
 WHERE c.user_id=p_user_id
 ),jsonb_build_object('cart_id',NULL,'version',0,'items','[]'::jsonb,'total_amount',0));
$$;

REVOKE ALL ON FUNCTION public.twiggy_v2_canonical_allergen(text),public.twiggy_v2_assert_dish_allowed(uuid,text),
 public.twiggy_v2_add_cart_item(uuid,text,integer,integer),public.twiggy_v2_update_cart_item(uuid,text,integer,integer),
 public.twiggy_v2_remove_cart_item(uuid,text),public.twiggy_v2_clear_cart(uuid),public.twiggy_v2_cart_snapshot(uuid),public.twiggy_v2_view_cart(uuid)
 FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.twiggy_v2_canonical_allergen(text),public.twiggy_v2_assert_dish_allowed(uuid,text),
 public.twiggy_v2_add_cart_item(uuid,text,integer,integer),public.twiggy_v2_update_cart_item(uuid,text,integer,integer),
 public.twiggy_v2_remove_cart_item(uuid,text),public.twiggy_v2_clear_cart(uuid),public.twiggy_v2_cart_snapshot(uuid),public.twiggy_v2_view_cart(uuid)
 TO service_role;


-- The backend must derive p_user_id from a verified JWT, not from tool arguments.
-- p_max_total is optional; supply only a spending limit explicitly authorized by the user.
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
 v_limit:=coalesce(p_max_total,v_profile.budget);
 IF v_limit<=0 THEN RAISE EXCEPTION 'INVALID_BUDGET'; END IF;
 FOR v_dish_id IN SELECT dish_id FROM public.cart_items WHERE cart_id=v_cart.id ORDER BY dish_id LOOP
  PERFORM public.twiggy_v2_assert_dish_allowed(p_user_id,v_dish_id);
 END LOOP;
 v_snapshot:=public.twiggy_v2_cart_snapshot(v_cart.id);
 SELECT coalesce(sum((x->>'subtotal')::bigint),0) INTO v_total FROM jsonb_array_elements(v_snapshot) x;
 IF v_total<=0 THEN RAISE EXCEPTION 'EMPTY_CART'; END IF;
 IF v_total>v_limit THEN RAISE EXCEPTION 'BUDGET_EXCEEDED'; END IF;
 -- Invalidate older previews of the same cart, even if the version is unchanged.
 UPDATE public.confirmations SET used=true WHERE cart_id=v_cart.id AND used=false;
 INSERT INTO public.confirmations(user_id,cart_id,cart_version,total_amount,cart_snapshot,approved_address,spending_limit)
 VALUES(p_user_id,v_cart.id,v_cart.version,v_total::integer,v_snapshot,v_profile.address,v_limit)
 RETURNING id,expires_at INTO v_confirmation,v_expires;
 RETURN jsonb_build_object('confirmation_id',v_confirmation,'expires_at',v_expires,
 'cart_version',v_cart.version,'items',v_snapshot,'total_amount',v_total,'delivery_address',v_profile.address,
 'requires_high_value_confirmation',v_total>2000);
END; $$;

-- Only invoke after a separate, explicit high-value confirmation from the human.
-- Do not expose this as an unrestricted LLM tool.
CREATE OR REPLACE FUNCTION public.twiggy_v2_approve_high_value_order(p_user_id uuid,p_confirmation_id uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_cart public.carts%ROWTYPE; v_confirmation public.confirmations%ROWTYPE;
BEGIN
 SELECT * INTO v_cart FROM public.carts WHERE user_id=p_user_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'CART_NOT_FOUND'; END IF;
 SELECT * INTO v_confirmation FROM public.confirmations WHERE id=p_confirmation_id
 AND user_id=p_user_id AND cart_id=v_cart.id FOR UPDATE;
 IF NOT FOUND OR v_confirmation.used OR v_confirmation.expires_at<=clock_timestamp() OR
 v_confirmation.cart_version<>v_cart.version OR v_confirmation.cart_snapshot IS DISTINCT FROM public.twiggy_v2_cart_snapshot(v_cart.id)
 THEN RAISE EXCEPTION 'INVALID_CONFIRMATION'; END IF;
 IF v_confirmation.total_amount<=2000 THEN RAISE EXCEPTION 'HIGH_VALUE_CONFIRMATION_NOT_REQUIRED'; END IF;
 UPDATE public.confirmations SET high_value_approved=true WHERE id=p_confirmation_id;
 RETURN jsonb_build_object('confirmation_id',p_confirmation_id,'high_value_approved',true);
END; $$;

-- The trusted backend must independently verify explicit user approval BEFORE invoking.
-- This function enforces preview binding and consumes the confirmation atomically.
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
 IF v_confirmation.spending_limit IS NULL OR v_total>v_confirmation.spending_limit THEN RAISE EXCEPTION 'BUDGET_EXCEEDED'; END IF;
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

-- Simulator: each call advances one eligible step, using demo intervals.
-- A backend background task should call it periodically; tracking also calls it.
CREATE OR REPLACE FUNCTION public.twiggy_v2_advance_order_status(p_order_id uuid)
RETURNS text LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_order public.orders%ROWTYPE; v_next text; v_wait interval;
BEGIN
 SELECT * INTO v_order FROM public.orders WHERE id=p_order_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'ORDER_NOT_FOUND'; END IF;
 CASE v_order.status
 WHEN 'PLACED' THEN v_next:='ACCEPTED'; v_wait:=interval '10 seconds';
 WHEN 'ACCEPTED' THEN v_next:='PREPARING'; v_wait:=interval '15 seconds';
 WHEN 'PREPARING' THEN v_next:='OUT_FOR_DELIVERY'; v_wait:=interval '30 seconds';
 WHEN 'OUT_FOR_DELIVERY' THEN v_next:='DELIVERED'; v_wait:=interval '45 seconds';
 ELSE RETURN v_order.status;
 END CASE;
 IF clock_timestamp()>=v_order.updated_at+v_wait THEN
  UPDATE public.orders SET status=v_next,updated_at=clock_timestamp() WHERE id=p_order_id;
  RETURN v_next;
 END IF;
 RETURN v_order.status;
END; $$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_track_order(p_user_id uuid,p_order_id uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_result jsonb;
BEGIN
 IF NOT EXISTS (SELECT 1 FROM public.orders WHERE id=p_order_id AND user_id=p_user_id)
 THEN RAISE EXCEPTION 'ORDER_NOT_FOUND'; END IF;
 PERFORM public.twiggy_v2_advance_order_status(p_order_id);
 SELECT jsonb_build_object('order_id',o.id,'status',o.status,'total_amount',o.total_amount,
 'delivery_address',o.delivery_address,'created_at',o.created_at,'updated_at',o.updated_at,
 'items',coalesce((SELECT jsonb_agg(jsonb_build_object('dish_id',i.dish_id,'quantity',i.quantity,'unit_price',i.unit_price))
 FROM public.order_items i WHERE i.order_id=o.id),'[]'::jsonb))
 INTO v_result FROM public.orders o WHERE o.id=p_order_id AND o.user_id=p_user_id;
 RETURN v_result;
END; $$;

CREATE OR REPLACE FUNCTION public.twiggy_v2_cancel_order(p_user_id uuid,p_order_id uuid)
RETURNS jsonb LANGUAGE plpgsql SECURITY INVOKER SET search_path = public AS $$
DECLARE v_order public.orders%ROWTYPE;
BEGIN
 SELECT * INTO v_order FROM public.orders WHERE id=p_order_id AND user_id=p_user_id FOR UPDATE;
 IF NOT FOUND THEN RAISE EXCEPTION 'ORDER_NOT_FOUND'; END IF;
 IF v_order.status='CANCELLED' THEN RETURN jsonb_build_object('order_id',p_order_id,'status','CANCELLED'); END IF;
 IF v_order.status NOT IN ('PLACED','ACCEPTED') THEN RAISE EXCEPTION 'ORDER_CANNOT_BE_CANCELLED'; END IF;
 UPDATE public.orders SET status='CANCELLED',updated_at=clock_timestamp() WHERE id=p_order_id;
 RETURN jsonb_build_object('order_id',p_order_id,'status','CANCELLED');
END; $$;

REVOKE ALL ON FUNCTION public.twiggy_v2_preview_order(uuid,integer),public.twiggy_v2_approve_high_value_order(uuid,uuid),
 public.twiggy_v2_place_order(uuid,uuid),public.twiggy_v2_advance_order_status(uuid),public.twiggy_v2_track_order(uuid,uuid),public.twiggy_v2_cancel_order(uuid,uuid)
 FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.twiggy_v2_preview_order(uuid,integer),public.twiggy_v2_approve_high_value_order(uuid,uuid),
 public.twiggy_v2_place_order(uuid,uuid),public.twiggy_v2_advance_order_status(uuid),public.twiggy_v2_track_order(uuid,uuid),public.twiggy_v2_cancel_order(uuid,uuid)
 TO service_role;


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
 budget=(p_profile->>'budget')::integer,lat=(p_profile->>'lat')::double precision,
 lng=(p_profile->>'lng')::double precision WHERE id=p_user_id;
 UPDATE public.carts SET version=version+1,updated_at=now() WHERE id=v_cart;
 UPDATE public.confirmations SET used=true WHERE cart_id=v_cart AND used=false;
END $$;
REVOKE ALL ON FUNCTION public.twiggy_v2_update_profile(uuid,jsonb) FROM PUBLIC,anon,authenticated;
GRANT EXECUTE ON FUNCTION public.twiggy_v2_update_profile(uuid,jsonb) TO service_role;
NOTIFY pgrst,'reload schema';

DO $$ DECLARE f record; BEGIN
 FOR f IN SELECT p.oid::regprocedure AS signature FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
 WHERE n.nspname='public' AND p.proname IN ('canonical_allergen','assert_dish_allowed','add_cart_item','update_cart_item','remove_cart_item','clear_cart','cart_snapshot','view_cart','preview_order','approve_high_value_order','place_order','advance_order_status','track_order','cancel_order')
 LOOP EXECUTE format('REVOKE ALL ON FUNCTION %s FROM PUBLIC,anon,authenticated',f.signature); END LOOP;
END $$;

COMMIT;
