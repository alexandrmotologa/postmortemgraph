-- Isolated PostgreSQL / Supabase schema for postmortemgraph
-- Security model:
--   - Uses anonymous key access with fail-closed workspace-scoped RLS.
--   - All functions are SECURITY INVOKER with explicit search_path.
--   - Migrations are idempotent and additive.

CREATE OR REPLACE FUNCTION public.postmortemgraph_current_workspace()
RETURNS text
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  headers_raw text;
  ws_id text;
BEGIN
  headers_raw := current_setting('request.headers', true);
  IF headers_raw IS NULL OR btrim(headers_raw) = '' THEN
    RETURN NULL;
  END IF;
  ws_id := lower(btrim(coalesce(headers_raw::jsonb ->> 'x-postmortemgraph-workspace-id', '')));
  IF ws_id ~ '^[a-z0-9][a-z0-9_-]{3,63}$' THEN
    RETURN ws_id;
  END IF;
  RETURN NULL;
EXCEPTION WHEN others THEN
  RETURN NULL;
END;
$$;

CREATE OR REPLACE FUNCTION public.postmortemgraph_current_rl_bucket()
RETURNS text
LANGUAGE plpgsql
STABLE
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  headers_raw text;
  bucket text;
BEGIN
  headers_raw := current_setting('request.headers', true);
  IF headers_raw IS NULL OR btrim(headers_raw) = '' THEN
    RETURN NULL;
  END IF;
  bucket := lower(btrim(coalesce(headers_raw::jsonb ->> 'x-postmortemgraph-rl-bucket', '')));
  IF bucket ~ '^[a-z0-9][a-z0-9:._-]{3,120}$' THEN
    RETURN bucket;
  END IF;
  RETURN NULL;
EXCEPTION WHEN others THEN
  RETURN NULL;
END;
$$;

CREATE TABLE IF NOT EXISTS public.postmortemgraph_incidents (
  id text PRIMARY KEY CHECK (id ~ '^[a-z0-9][a-z0-9_-]{3,63}$'),
  workspace_id text NOT NULL CHECK (workspace_id ~ '^[a-z0-9][a-z0-9_-]{3,63}$'),
  title text NOT NULL CHECK (char_length(title) BETWEEN 3 AND 240),
  severity text NOT NULL CHECK (severity IN ('SEV1', 'SEV2', 'SEV3', 'SEV4')),
  service_name text NOT NULL CHECK (char_length(service_name) BETWEEN 1 AND 120),
  status text NOT NULL CHECK (status IN ('DRAFT', 'AWAITING_REVIEW', 'APPROVED', 'REJECTED')),
  incident_date text NOT NULL CHECK (incident_date ~ '^\d{4}-\d{2}-\d{2}$'),
  default_timezone text NOT NULL DEFAULT 'UTC' CHECK (char_length(default_timezone) BETWEEN 2 AND 64),
  raw_transcript text NOT NULL CHECK (char_length(raw_transcript) <= 25000),
  summary text NOT NULL DEFAULT '',
  metrics_json jsonb NOT NULL DEFAULT '{}'::jsonb,
  timeline_json jsonb NOT NULL DEFAULT '[]'::jsonb,
  whys_json jsonb NOT NULL DEFAULT '[]'::jsonb,
  blame_findings jsonb NOT NULL DEFAULT '[]'::jsonb,
  action_items jsonb NOT NULL DEFAULT '[]'::jsonb,
  pipeline_log jsonb NOT NULL DEFAULT '[]'::jsonb,
  reviewer_name text,
  review_note text,
  approved_at timestamptz,
  llm_mode text NOT NULL DEFAULT 'deterministic',
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS idx_postmortemgraph_incidents_ws_created
  ON public.postmortemgraph_incidents (workspace_id, created_at DESC);

CREATE INDEX IF NOT EXISTS idx_postmortemgraph_incidents_ws_status
  ON public.postmortemgraph_incidents (workspace_id, status);

ALTER TABLE public.postmortemgraph_incidents ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'postmortemgraph_incidents'
      AND policyname = 'postmortemgraph_incidents_ws_select'
  ) THEN
    CREATE POLICY postmortemgraph_incidents_ws_select
      ON public.postmortemgraph_incidents
      FOR SELECT
      TO anon, authenticated
      USING (workspace_id = public.postmortemgraph_current_workspace());
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'postmortemgraph_incidents'
      AND policyname = 'postmortemgraph_incidents_ws_insert'
  ) THEN
    CREATE POLICY postmortemgraph_incidents_ws_insert
      ON public.postmortemgraph_incidents
      FOR INSERT
      TO anon, authenticated
      WITH CHECK (workspace_id = public.postmortemgraph_current_workspace());
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'postmortemgraph_incidents'
      AND policyname = 'postmortemgraph_incidents_ws_update'
  ) THEN
    CREATE POLICY postmortemgraph_incidents_ws_update
      ON public.postmortemgraph_incidents
      FOR UPDATE
      TO anon, authenticated
      USING (workspace_id = public.postmortemgraph_current_workspace())
      WITH CHECK (workspace_id = public.postmortemgraph_current_workspace());
  END IF;

  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'postmortemgraph_incidents'
      AND policyname = 'postmortemgraph_incidents_ws_delete'
  ) THEN
    CREATE POLICY postmortemgraph_incidents_ws_delete
      ON public.postmortemgraph_incidents
      FOR DELETE
      TO anon, authenticated
      USING (workspace_id = public.postmortemgraph_current_workspace());
  END IF;
END;
$$;

CREATE TABLE IF NOT EXISTS public.postmortemgraph_rate_limits (
  bucket text PRIMARY KEY CHECK (bucket ~ '^[a-z0-9][a-z0-9:._-]{3,120}$'),
  window_start timestamptz NOT NULL DEFAULT now(),
  request_count integer NOT NULL DEFAULT 0 CHECK (request_count >= 0),
  updated_at timestamptz NOT NULL DEFAULT now()
);

ALTER TABLE public.postmortemgraph_rate_limits ENABLE ROW LEVEL SECURITY;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_policies
    WHERE schemaname = 'public'
      AND tablename = 'postmortemgraph_rate_limits'
      AND policyname = 'postmortemgraph_rate_limits_bucket_all'
  ) THEN
    CREATE POLICY postmortemgraph_rate_limits_bucket_all
      ON public.postmortemgraph_rate_limits
      FOR ALL
      TO anon, authenticated
      USING (bucket = public.postmortemgraph_current_rl_bucket())
      WITH CHECK (bucket = public.postmortemgraph_current_rl_bucket());
  END IF;
END;
$$;

CREATE OR REPLACE FUNCTION public.postmortemgraph_consume_rate_limit(
  p_bucket text,
  p_limit integer DEFAULT 60,
  p_window_seconds integer DEFAULT 60
)
RETURNS TABLE (
  allowed boolean,
  remaining integer,
  reset_at timestamptz
)
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = public
AS $$
DECLARE
  v_now timestamptz := now();
  v_active_bucket text := public.postmortemgraph_current_rl_bucket();
  v_row public.postmortemgraph_rate_limits%ROWTYPE;
BEGIN
  IF v_active_bucket IS NULL OR p_bucket IS NULL OR lower(btrim(p_bucket)) <> v_active_bucket THEN
    RETURN QUERY SELECT false, 0, v_now + make_interval(secs => greatest(p_window_seconds, 1));
    RETURN;
  END IF;

  IF p_limit < 1 OR p_window_seconds < 1 THEN
    RAISE EXCEPTION 'Invalid rate limit configuration';
  END IF;

  INSERT INTO public.postmortemgraph_rate_limits (bucket, window_start, request_count, updated_at)
  VALUES (v_active_bucket, v_now, 1, v_now)
  ON CONFLICT (bucket) DO UPDATE
  SET
    window_start = CASE
      WHEN public.postmortemgraph_rate_limits.window_start + make_interval(secs => p_window_seconds) <= v_now
        THEN v_now
      ELSE public.postmortemgraph_rate_limits.window_start
    END,
    request_count = CASE
      WHEN public.postmortemgraph_rate_limits.window_start + make_interval(secs => p_window_seconds) <= v_now
        THEN 1
      ELSE public.postmortemgraph_rate_limits.request_count + 1
    END,
    updated_at = v_now
  RETURNING * INTO v_row;

  RETURN QUERY SELECT
    (v_row.request_count <= p_limit),
    greatest(p_limit - v_row.request_count, 0),
    v_row.window_start + make_interval(secs => p_window_seconds);
END;
$$;

GRANT SELECT, INSERT, UPDATE, DELETE ON public.postmortemgraph_incidents TO anon, authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.postmortemgraph_rate_limits TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.postmortemgraph_current_workspace() TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.postmortemgraph_current_rl_bucket() TO anon, authenticated;
GRANT EXECUTE ON FUNCTION public.postmortemgraph_consume_rate_limit(text, integer, integer) TO anon, authenticated;
