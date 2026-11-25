# VS Code Copilot and Runtime Agent Approach

## Purpose

VS Code Copilot will help the development team design and build the solution, but it will not act as the runtime agent used by the deployed application.

The distinction is:

- **VS Code Copilot:** A development assistant used to create agent instructions, application code, Snowflake queries, tools and tests.
- **Runtime agent:** A deployed AI service that receives questions from the Streamlit application, accesses approved data and returns the analysis shown to users.

## Local Development and Testing

During development, the Streamlit application will run locally from VS Code. It will call a development runtime agent configured in Snowflake.

```text
VS Code and local Streamlit
             |
             v
Development runtime agent in Snowflake
             |
             v
Approved development views and data
```

Copilot will assist with writing and refining the agent configuration, but the actual agent response will come from the development runtime agent. Mock responses can be used temporarily for UI and offline testing if runtime access is not yet available.

## Agent Components

The runtime agent is more than a single prompt. It consists of version-controlled instructions, data definitions, tools and response contracts.

```text
agents/
  ea_analysis_agent.yaml       Main agent model, instructions and tool configuration

prompts/
  orchestrator.md              Interprets the question and identifies relevant lenses
  growth.md                    Growth analysis instructions
  sustainability.md            Sustainability analysis instructions
  customer_value.md            Customer Value analysis instructions
  ops_cost.md                  Operations Cost analysis instructions

semantic/
  ea_semantic_view.sql         Approved metrics, dimensions, joins and synonyms

tools/
  snowflake_query.py           Controlled read-only data access
  calculation_tools.py         Approved deterministic calculations
  sql_validator.py             Validates generated queries before execution
  html_renderer.py             Converts structured results into the final presentation

schemas/
  scenario_schema.json         Required question, filter, lever and lens structure
  result_schema.json           Standard result, source, assumption and limitation structure

tests/
  agent_test_questions.json    Approved questions and expected agent behavior
```

The exact implementation may be consolidated for the initial proof of concept, but these responsibilities should remain logically separate.

## How the Runtime Agent Works

For each request, the runtime agent will:

1. Interpret the user's question.
2. Identify the applicable filters, metrics, levers and business lenses.
3. Ask the user to confirm the interpreted scenario when necessary.
4. Use approved tools to retrieve read-only Snowflake data.
5. Pass verified data to deterministic calculation tools.
6. Produce lens-specific analysis without inventing unsupported values.
7. Return a structured response containing results, sources, assumptions and limitations.
8. Allow the Streamlit application to render the response as HTML.

For the initial proof of concept, this may be implemented as one runtime agent with four logical lens modules. Separate deployable lens agents can be introduced later if ownership, scale or security requirements justify them.

## Environment Configuration

The same source-controlled agent definition should be deployed to separate environments with environment-specific resources:

| Configuration | Development | Production |
| --- | --- | --- |
| Agent | Development agent or live draft version | Tested and versioned production agent |
| Data | Approved development views | Approved production views |
| Warehouse | Development warehouse | Production warehouse |
| Role | Restricted development role | Restricted application role |
| Streamlit | Runs locally during development | Runs in the Snowflake container runtime |

Database names, schemas, warehouses, roles and agent versions should be supplied through environment configuration rather than embedded in prompts or application logic.

## Deployment

After validation, the same agent instructions and tools will be promoted to a production runtime agent. The Streamlit application will then be deployed in Snowflake and invoke that production agent.

```text
Streamlit application in Snowflake
               |
               v
Production runtime agent
               |
               v
Approved production views and data
```

The agent configuration—including its instructions, available tools, data definitions and response format—will be maintained in source control and deployed consistently across development and production environments.

The production application should invoke a tested, versioned agent rather than a mutable development configuration. This provides controlled promotion, traceability and rollback if an agent change produces unexpected results.

## Recommendation

Use VS Code Copilot for development and prototyping, configure the actual runtime agent in Snowflake, test the development agent through the locally running Streamlit application, and promote the tested configuration for production deployment.
