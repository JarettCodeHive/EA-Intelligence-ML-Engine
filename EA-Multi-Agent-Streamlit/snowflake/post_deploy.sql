-- Run after `snow streamlit deploy` if the CLI/deployment workflow did not
-- automatically publish a live version or grant viewer access.

ALTER STREAMLIT CPS_DB.CPS_CPSBIAPOC_BR.EA_MULTI_AGENT_STREAMLIT
  ADD LIVE VERSION FROM LAST;

-- Replace the role below if application viewers use a dedicated read-only role.
GRANT USAGE ON STREAMLIT CPS_DB.CPS_CPSBIAPOC_BR.EA_MULTI_AGENT_STREAMLIT
  TO ROLE CPS_CPSBIAPOC_ETL_ROLE;

SHOW VERSIONS IN STREAMLIT CPS_DB.CPS_CPSBIAPOC_BR.EA_MULTI_AGENT_STREAMLIT;
