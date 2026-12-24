# Project rules

"CareerOS AI" is a temporary internal name. Keep the display name in one config
setting, and use neutral folder names such as `frontend` and `backend`.

## Scope
- Follow `docs/PRD.md`. Don't add features outside it.
- Build the modules in order: Career Dashboard, AI Career Analyzer, Career AI Agent.
- Don't start a new module until the current one works and I approve moving on.

## Workflow
- Before coding a module, split it into small steps with requirement IDs.
- Wait for my approval of the step list.
- Implement one step, then stop. Tell me how to run and check it.
- Wait for me to say "next".
- If the PRD has a gap or contradiction, ask me before deciding.

## Stack
- Frontend: Angular, TypeScript, Angular Material.
- Backend: Python, FastAPI, Pydantic, SQLAlchemy, Alembic, SQLite.
- AI: LangChain, LangGraph, Sentence Transformers, ChromaDB.
- Ask before adding any other dependency. Pin dependency versions.

## Quality
- Write tests for each step and run them before saying it's done.
- Report failing or skipped tests honestly.
- Validate API inputs and AI-generated structured outputs.
- Explain key design decisions briefly after each step.

## Security and privacy
- Keep secrets in environment variables. Never commit `.env` files.
- Use dummy data in code and tests. Never log document contents.
- Treat uploaded documents as untrusted input.
- The agent must get my approval before changing records or taking external actions.

## Hardware
- The development machine has 8 GB RAM, no GPU and runs Windows 10.
- Prefer lightweight tools and avoid running several heavy services at once.
