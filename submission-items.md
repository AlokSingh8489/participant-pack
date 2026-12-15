# Submission items

Larkmoor Foods sales assistant, participant as1063. Links for the submission form (project plan, Phase 4).

| # | Item | Link |
|---|---|---|
| 1 | GitHub project | https://github.com/AlokSingh8489/participant-pack/ |
| 2 | Chatbot app URL (`chat-as1063`) | https://chat-as1063-7405606500222207.7.azure.databricksapps.com |
| 3 | MCP server app URL (`mcp-as1063`) | https://mcp-as1063-7405606500222207.7.azure.databricksapps.com/mcp |
| 4a | Dashboard: Larkmoor sales (as1063) | https://adb-7405606500222207.7.azuredatabricks.net/dashboardsv3/01f1f86b593e1cee8f379d8764d17ab3/published |
| 4b | Genie Agent: Larkmoor sales (as1063) | https://adb-7405606500222207.7.azuredatabricks.net/genie/rooms/01f1f8685e551123b4f73eeaf87f2bba |

## Notes for reviewers
- All four Databricks links need a sign-in to workspace `adb-7405606500222207`. The group `ai-native-reviewers` has
  CAN_USE on both apps, CAN_RUN on the dashboard and the Genie Agent, and read access to schema `ai_workshop.as1063`
  (task 3.5).
- The chatbot opens in a browser. The MCP server URL is for MCP clients such as Claude Code: see
  `larkmoor-lab/docs/claude-code-mcp.md`.
- Every resource is deployed by GitHub Actions from `larkmoor-lab/databricks.yml`; see the Actions tab for the runs.
