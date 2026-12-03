-- Administrative prerequisites for EA Multi-Agent Streamlit.
-- Review object names and security policy before execution.
-- These statements require administrative privileges in the target account.

-- 1. Container compute for the Streamlit Python application.
CREATE COMPUTE POOL IF NOT EXISTS EA_STREAMLIT_POOL
  MIN_NODES = 1
  MAX_NODES = 1
  INSTANCE_FAMILY = CPU_X64_XS;

-- 2. PyPI access for dependencies such as Streamlit, Markdown, and ReportLab.
-- Snowflake Artifact Repository is preferred when available. This EAI is the
-- documented fallback for accounts that install directly from PyPI.
CREATE OR REPLACE EXTERNAL ACCESS INTEGRATION EA_STREAMLIT_PYPI_EAI
  ALLOWED_NETWORK_RULES = (SNOWFLAKE.EXTERNAL_ACCESS.PYPI_RULE)
  ENABLED = TRUE;

-- 3. Allow the current application/deployment role to create and run the app.
GRANT USAGE ON COMPUTE POOL EA_STREAMLIT_POOL
  TO ROLE CPS_CPSBIAPOC_ETL_ROLE;

GRANT USAGE ON INTEGRATION EA_STREAMLIT_PYPI_EAI
  TO ROLE CPS_CPSBIAPOC_ETL_ROLE;

GRANT USAGE ON WAREHOUSE CPS_CPSBIAPOC_ETL_WH
  TO ROLE CPS_CPSBIAPOC_ETL_ROLE;

GRANT USAGE ON DATABASE CPS_DB
  TO ROLE CPS_CPSBIAPOC_ETL_ROLE;

GRANT USAGE, CREATE STREAMLIT, CREATE STAGE
  ON SCHEMA CPS_DB.CPS_CPSBIAPOC_BR
  TO ROLE CPS_CPSBIAPOC_ETL_ROLE;

-- 4. Cortex Agent invocation privileges.
GRANT DATABASE ROLE SNOWFLAKE.CORTEX_AGENT_USER
  TO ROLE CPS_CPSBIAPOC_ETL_ROLE;

GRANT USAGE ON AGENT CPS_DB.CPS_CPSBIAPOC_BR.GROWTH_AGENT
  TO ROLE CPS_CPSBIAPOC_ETL_ROLE;

GRANT USAGE ON AGENT CPS_DB.CPS_CPSBIAPOC_BR.OPS_COST_AGENT
  TO ROLE CPS_CPSBIAPOC_ETL_ROLE;

-- 5. REQUIRED: Grant this role access to every tool used by both Agents.
-- Add only the applicable grants after inspecting the deployed Agent specs.
-- Examples:
-- GRANT SELECT ON SEMANTIC VIEW <db>.<schema>.<semantic_view>
--   TO ROLE CPS_CPSBIAPOC_ETL_ROLE;
-- GRANT SELECT ON TABLE <db>.<schema>.<table>
--   TO ROLE CPS_CPSBIAPOC_ETL_ROLE;
-- GRANT USAGE ON CORTEX SEARCH SERVICE <db>.<schema>.<service>
--   TO ROLE CPS_CPSBIAPOC_ETL_ROLE;
-- GRANT USAGE ON FUNCTION <db>.<schema>.<function>(<arg_types>)
--   TO ROLE CPS_CPSBIAPOC_ETL_ROLE;
-- GRANT USAGE ON PROCEDURE <db>.<schema>.<procedure>(<arg_types>)
--   TO ROLE CPS_CPSBIAPOC_ETL_ROLE;
-- GRANT USAGE ON AGENT <db>.<schema>.<referenced_subagent>
--   TO ROLE CPS_CPSBIAPOC_ETL_ROLE;
