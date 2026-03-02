<system_context>
This is a monorepo containing our Node.js API and React web app.
The project uses TypeScript, ESLint, and Prettier.
For detailed documentation, please refer to the files in the .context/ directory.
</system_context>

<file_map>
- @.context/substrate.md: Overall system architecture
- @.context/auth/auth_patterns.md: Authentication logic details
- @.context/guidelines.md: Our engineering best practices
</file_map>

<common_tasks>
- To run tests for the API, use: `npm test --workspace=api`
- To start the development server: `npm start`
</common_tasks>

Do not introduce new dependencies without explicit approval.
Always try to use existing shared components first.