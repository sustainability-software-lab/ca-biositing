-- ============================================================================
-- Database Reset: Phase 1 - Wipe Schemas and Restore Core Infrastructure
-- ============================================================================
-- This script is executed as the 'postgres' superuser and performs:
--   1. Drop all application schemas (ca_biositing, data_portal, public, auth)
--   2. Recreate the public schema
--   3. Grant basic permissions to admin and public
--   4. Enable required PostGIS and utility extensions
-- ============================================================================

-- Drop schemas (this will cascade-delete all contained objects)
{% for schema in schemas + private_schemas %}
DROP SCHEMA IF EXISTS {{ schema }} CASCADE;
{% endfor %}

-- Recreate schemas as current user (postgres)
{% for schema in schemas + private_schemas %}
CREATE SCHEMA {{ schema }};
GRANT ALL ON SCHEMA {{ schema }} TO {{ biocirv_user }};
{% endfor %}

-- Restore basic permissions on public schema
GRANT ALL ON SCHEMA public TO {{ admin_role }};
GRANT USAGE ON SCHEMA public TO public;
GRANT ALL ON SCHEMA public TO {{ biocirv_user }};
GRANT USAGE ON SCHEMA public TO {{ biocirv_readonly }};

-- Enable required extensions
{% for ext in extensions %}
CREATE EXTENSION IF NOT EXISTS {{ ext }};
{% endfor %}

-- Confirmation message
SELECT 'Phase 1 Complete: Schemas wiped and extensions restored' AS reset_status;
