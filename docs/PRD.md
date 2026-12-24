# CareerOS AI
## Product Requirements Document (PRD)

**Version:** 2.0  
**Date:** December 24, 2026  
**Product Type:** AI-powered personal career management platform  
**Initial Release:** MVP  
**Primary Platform:** Web application  
**Architecture:** Modular full-stack application with integrated AI services

---

# 1. Executive Summary

CareerOS AI is a personal career management platform that helps individuals organise job applications, analyse career opportunities, prepare for interviews and automate career-related workflows using Generative AI and Agentic AI.

The application combines three core modules:

1. Career Dashboard
2. AI Career Analyzer
3. Career AI Agent

Instead of building multiple independent applications for job tracking, resume analysis, interview preparation and learning management, CareerOS consolidates these capabilities into three integrated modules.

The product will initially target a single user and operate locally or in a low-cost development environment.

The architecture should support future expansion into a multi-user application.

## 1.1 Product Vision

Build a practical AI-powered career assistant that helps individuals manage their job search, understand job requirements, identify skill gaps and prepare effectively for career opportunities.

## 1.2 Problem Statement

Job seekers frequently use disconnected tools to:

- Track job applications.
- Store job descriptions and recruiter information.
- Compare resumes against job requirements.
- Identify missing technical skills.
- Prepare for technical interviews.
- Maintain interview notes.
- Organise career-related documents.
- Plan professional development.

CareerOS aims to consolidate these activities into a single application with AI-assisted capabilities.

---

# 2. Product Scope

## 2.1 Core Modules

| Module | Primary responsibility |
|---|---|
| Career Dashboard | Job application and career activity management |
| AI Career Analyzer | Resume analysis, skill matching, interview preparation and RAG |
| Career AI Agent | Multi-step career workflows and approval-based automation |

## 2.2 Out of Scope

The initial product will not include:

- Separate learning management application.
- Separate interview management application.
- Separate document management application.
- Automated job applications on third-party portals.
- Autonomous recruiter communication.
- Multiple independent AI agents.
- Enterprise account management.
- Real-time recruitment analytics.
- Automated salary negotiation.
- Mobile application.

Useful capabilities from these areas will be integrated into the three core modules where appropriate.

---

# 3. Target Users

## Primary Persona: Active Job Seeker

An individual applying for jobs across multiple companies.

Needs:
- Manage application status.
- Track interviews.
- Store job descriptions.
- Organise recruiter details.
- Set follow-up dates.

## Secondary Persona: Career Transitioner

An individual moving into a new technology or professional domain.

Needs:
- Compare job requirements with existing skills.
- Identify learning gaps.
- Prepare for technical interviews.
- Generate personalised preparation plans.

## Secondary Persona: Interview Candidate

An individual preparing for technical and behavioural interviews.

Needs:
- Generate role-specific questions.
- Practise answers.
- Receive feedback.
- Save preparation notes.

---

# 4. Module 1: Career Dashboard

## 4.1 Objective

Provide a central dashboard to manage job opportunities and monitor career activities.

## 4.2 Functional Requirements

### Job Application Management

- FR-CD-001: Add a job application.
- FR-CD-002: View all saved applications.
- FR-CD-003: View individual application details.
- FR-CD-004: Edit application information.
- FR-CD-005: Delete applications.
- FR-CD-006: Search by company or job title.
- FR-CD-007: Filter applications by status.
- FR-CD-008: Sort applications by application date.
- FR-CD-009: Store job descriptions.
- FR-CD-010: Store recruiter information.
- FR-CD-011: Maintain application notes.
- FR-CD-012: Set follow-up dates.
- FR-CD-013: Record interview dates.
- FR-CD-014: Maintain application history.

### Application Statuses

- Saved
- Applied
- Assessment
- Interview
- HR Discussion
- Offer
- Rejected
- Withdrawn

### Application Information

| Field | Description |
|---|---|
| Company | Employer name |
| Job title | Position name |
| Job description | Complete job description |
| Location | Job location |
| Job URL | Original posting |
| Employment type | Full-time, contract, etc. |
| Experience required | Required experience |
| Current CTC | Optional |
| Expected CTC | Optional |
| Offered CTC | Optional |
| Status | Current application stage |
| Applied date | Application date |
| Recruiter name | Contact person |
| Recruiter email | Contact email |
| Interview date | Scheduled interview |
| Follow-up date | Next follow-up |
| Notes | Additional information |

## 4.3 Dashboard Overview

The dashboard should display:

- Total applications.
- Applications by status.
- Upcoming interviews.
- Pending follow-ups.
- Recently added applications.
- Recent AI analysis activity.

## 4.4 Acceptance Criteria

- Users can perform complete CRUD operations.
- Application records persist after application restart.
- Filters and search work together.
- Dashboard statistics reflect actual database records.
- Invalid application data is rejected.
- Delete operations require confirmation.

---

# 5. Module 2: AI Career Analyzer

## 5.1 Objective

Provide an AI workspace that analyses career documents and job requirements, generates interview preparation material and answers questions using personal career documents.

This module combines multiple AI capabilities without creating separate product modules.

## 5.2 Functional Requirements

### Resume Processing

- FR-ACA-001: Upload PDF resumes.
- FR-ACA-002: Upload DOCX resumes.
- FR-ACA-003: Extract text from uploaded documents.
- FR-ACA-004: Store resume metadata.
- FR-ACA-005: Allow users to select an existing resume.

### Job Description Analysis

- FR-ACA-006: Select a saved job application.
- FR-ACA-007: Accept pasted job descriptions.
- FR-ACA-008: Extract job requirements.
- FR-ACA-009: Identify technical skills.
- FR-ACA-010: Identify experience requirements.
- FR-ACA-011: Identify relevant responsibilities.

### Resume and JD Matching

- FR-ACA-012: Compare resume content with job requirements.
- FR-ACA-013: Identify matching skills.
- FR-ACA-014: Identify missing or insufficiently evidenced skills.
- FR-ACA-015: Generate improvement recommendations.
- FR-ACA-016: Suggest relevant ATS keywords.
- FR-ACA-017: Generate a structured analysis report.
- FR-ACA-018: Store analysis history.

### Interview Preparation

- FR-ACA-019: Generate technical interview questions.
- FR-ACA-020: Generate behavioural questions.
- FR-ACA-021: Generate scenario-based questions.
- FR-ACA-022: Generate questions based on skill gaps.
- FR-ACA-023: Allow users to submit answers.
- FR-ACA-024: Evaluate answers.
- FR-ACA-025: Provide improvement suggestions.
- FR-ACA-026: Save interview practice sessions.

### Document-Based Q&A

- FR-ACA-027: Upload career-related documents.
- FR-ACA-028: Extract document text.
- FR-ACA-029: Generate document embeddings.
- FR-ACA-030: Store embeddings in a vector database.
- FR-ACA-031: Retrieve relevant document sections.
- FR-ACA-032: Answer questions using retrieved information.
- FR-ACA-033: Display source references.
- FR-ACA-034: Prevent unsupported answers when relevant context is unavailable.

## 5.3 Resume Analysis Output

The analysis should return:

1. Resume summary.
2. Job description summary.
3. Matching skills.
4. Missing skills.
5. Experience alignment.
6. Relevant keywords.
7. Resume improvement suggestions.
8. Interview preparation topics.
9. Analysis limitations.

The system must distinguish between demonstrated experience, self-reported skills, skills currently being learned and skills not evidenced in the resume.

It must never invent employment history, project experience or technical expertise.

## 5.4 Interview Answer Evaluation

Evaluate answers using:

| Criterion | Description |
|---|---|
| Relevance | Addresses the question |
| Technical accuracy | Demonstrates correct understanding |
| Clarity | Communicates ideas clearly |
| Completeness | Covers important details |
| Practical knowledge | Shows real-world understanding |

Feedback must explain strengths and weaknesses, not simply provide a numerical score.

## 5.5 RAG Requirements

Implement a Retrieval-Augmented Generation pipeline:

1. Document upload.
2. Text extraction.
3. Text cleaning.
4. Document chunking.
5. Embedding generation.
6. Vector storage.
7. Similarity-based retrieval.
8. Context construction.
9. LLM response generation.
10. Source attribution.

### RAG Technology

- Sentence Transformers.
- Hugging Face.
- ChromaDB.
- LangChain.
- LLM provider abstraction.

### RAG Evaluation

Evaluate:

- Retrieval relevance.
- Context relevance.
- Answer faithfulness.
- Answer relevance.
- Source attribution.

Use RAGAS where appropriate, alongside manually reviewed test cases.

## 5.6 Acceptance Criteria

- PDF and DOCX files are parsed successfully or return meaningful errors.
- Analysis output follows a validated response schema.
- Resume/JD comparison uses supplied information.
- Missing skills are not represented as existing skills.
- Interview questions relate to the selected job.
- Answers receive structured feedback.
- RAG answers include source references.
- Unsupported questions receive an appropriate uncertainty response.
- Analysis results can be retrieved later.

---

# 6. Module 3: Career AI Agent

## 6.1 Objective

Provide a conversational AI agent capable of coordinating multiple career-related operations through controlled workflows.

The initial release will use a single orchestrated agent workflow implemented with LangGraph rather than multiple autonomous agents.

## 6.2 Functional Requirements

- FR-CAA-001: Accept natural language requests.
- FR-CAA-002: Retrieve relevant job application information.
- FR-CAA-003: Retrieve resume analysis results.
- FR-CAA-004: Access relevant career knowledge through RAG.
- FR-CAA-005: Analyse job requirements.
- FR-CAA-006: Identify candidate skill gaps.
- FR-CAA-007: Generate learning recommendations.
- FR-CAA-008: Generate interview preparation plans.
- FR-CAA-009: Create proposed learning tasks.
- FR-CAA-010: Maintain workflow state.
- FR-CAA-011: Support human approval.
- FR-CAA-012: Persist workflow results.
- FR-CAA-013: Handle workflow errors and retries.
- FR-CAA-014: Maintain conversation context.

## 6.3 Example User Requests

- "Show my active job applications."
- "Analyse this GenAI Engineer job."
- "Compare this job with my latest resume."
- "Identify the top five skills I need to improve."
- "Create a seven-day preparation plan."
- "Generate technical interview questions."
- "Prepare me for an upcoming interview."
- "Show applications requiring follow-up."

## 6.4 Primary Agent Workflow

### Use Case: Job Opportunity Preparation

**Input:** Analyse a job opportunity and prepare the user for an interview.

Workflow:

1. Receive the user's request.
2. Retrieve the selected job description.
3. Retrieve the candidate's resume.
4. Analyse job requirements.
5. Identify matching and missing skills.
6. Retrieve relevant career notes using RAG.
7. Generate interview questions.
8. Generate a preparation plan.
9. Present proposed learning tasks.
10. Pause for user approval.
11. Save approved tasks.
12. Record the workflow result.

### Human-in-the-Loop

The agent must request approval before:

- Creating a batch of learning tasks.
- Changing existing application records.
- Sending external communications.
- Performing external tool actions.

The initial version should only create internal records after approval. External actions can be introduced later.

## 6.5 Agent Architecture

- LangGraph for workflow orchestration.
- LangChain for model and tool integrations.
- Pydantic for structured inputs and outputs.
- Checkpointing for workflow persistence.
- Human approval through interrupts.
- Explicitly scoped tools for database operations.

## 6.6 MCP Extension

MCP is a future integration capability, not a mandatory dependency for the first agent workflow.

Potential tools:

- Retrieve job applications.
- Search career documents.
- Create learning tasks.
- Retrieve interview history.

MCP should be added after the same operations work reliably through normal application services.

## 6.7 Acceptance Criteria

- Agent responds to supported natural language requests.
- Agent retrieves the correct application information.
- Workflow state is preserved across approval pauses.
- The user can approve or reject proposed actions.
- Approved actions are saved.
- Rejected actions are not executed.
- Failed workflow steps return understandable errors.
- The agent cannot execute unrestricted database queries or arbitrary commands.

---

# 7. Technology Stack

## 7.1 Frontend

| Technology | Purpose |
|---|---|
| Angular | Web application |
| TypeScript | Frontend programming |
| Angular Material | UI components |
| RxJS | Asynchronous operations |
| Angular Router | Navigation |
| Reactive Forms | Form management |
| HttpClient | API integration |

## 7.2 Backend

| Technology | Purpose |
|---|---|
| Python | Backend and AI development |
| FastAPI | REST APIs |
| Pydantic | Validation and schemas |
| SQLAlchemy | ORM |
| Alembic | Database migrations |
| Pytest | Automated tests |

## 7.3 AI and ML

| Technology | Purpose |
|---|---|
| LLM provider API | Text generation |
| LangChain | LLM integrations |
| LangGraph | Agent orchestration |
| Hugging Face | Models and embedding ecosystem |
| Sentence Transformers | Embeddings |
| ChromaDB | Vector database |
| Scikit-learn | Traditional job relevance scoring |
| MCP SDK | External tool integration extension |

## 7.4 Evaluation and Monitoring

| Technology | Purpose |
|---|---|
| RAGAS | RAG evaluation |
| Langfuse | LLM tracing and observability |
| Pytest | AI workflow tests |
| Structured logging | Backend monitoring |

## 7.5 Infrastructure

| Technology | Purpose |
|---|---|
| SQLite | Initial database |
| PostgreSQL | Future database |
| Git | Version control |
| GitHub | Repository |
| GitHub Actions | CI/CD |
| Docker | Containerisation |

### Hardware Considerations

Initial development environment:

- 8 GB RAM.
- 256 GB SSD.
- Older-generation Intel CPU.
- No dedicated GPU.
- Windows 10.

Use SQLite initially, lightweight embedding models and an external LLM provider with a free allowance where available. Keep the model integration replaceable.

Avoid running several heavy services concurrently.

---

# 8. System Architecture

## 8.1 Logical Architecture

Angular Frontend
↓
FastAPI Backend
↓
Application Services
↓
┌────────────────┬──────────────────┬────────────────┐
│ Career Service │ Analyzer Service │ Agent Service  │
└────────────────┴──────────────────┴────────────────┘
↓
┌────────────────┬──────────────────┬────────────────┐
│ SQL Database   │ Vector Database  │ LLM Provider   │
└────────────────┴──────────────────┴────────────────┘

## 8.2 Architectural Principles

- Modular monolith for the initial release.
- Separate business logic from AI orchestration.
- Keep AI provider integrations replaceable.
- Use shared application services for database operations.
- Avoid unnecessary microservices.
- Validate all AI-generated structured outputs.
- Keep document processing separate from API routing.
- Add authentication before a multi-user release.

---

# 9. Database Design

The initial database should remain small.

## 9.1 Core Tables

### Job Applications

- id
- company
- job_title
- job_description
- location
- job_url
- employment_type
- status
- current_ctc
- expected_ctc
- offered_ctc
- applied_on
- follow_up_date
- recruiter_name
- recruiter_email
- interview_date
- notes
- created_at
- updated_at

### Resumes

- id
- file_name
- file_path
- extracted_text
- uploaded_at
- version

### Documents

- id
- file_name
- file_type
- file_path
- extracted_text
- uploaded_at

### Analysis Results

- id
- resume_id
- job_application_id
- analysis_type
- analysis_result
- created_at

### Interview Sessions

- id
- job_application_id
- session_type
- created_at

### Interview Questions

- id
- session_id
- question
- category
- difficulty

### Interview Answers

- id
- question_id
- answer
- feedback
- evaluation_score
- created_at

### AI Conversations

- id
- title
- created_at
- updated_at

### AI Messages

- id
- conversation_id
- role
- message
- created_at

### Agent Workflow Runs

- id
- workflow_type
- workflow_status
- input_data
- result_data
- created_at
- completed_at

### Learning Tasks

- id
- title
- description
- related_job_id
- due_date
- status
- created_at
- completed_at

## 9.2 Database Principles

- Use primary and foreign keys.
- Add indexes for frequently searched fields.
- Use timestamps for record history.
- Use migrations when schema changes.
- Store vector embeddings separately from relational records.
- Store uploaded files outside the database.
- Do not store API secrets in application tables.

---

# 10. API Specification

Base path: `/api/v1`

## 10.1 Career Dashboard APIs

| Method | Endpoint |
|---|---|
| GET | `/jobs` |
| GET | `/jobs/{id}` |
| POST | `/jobs` |
| PUT | `/jobs/{id}` |
| DELETE | `/jobs/{id}` |
| GET | `/dashboard/stats` |
| GET | `/dashboard/follow-ups` |

## 10.2 AI Career Analyzer APIs

| Method | Endpoint |
|---|---|
| POST | `/analyzer/resumes/upload` |
| POST | `/analyzer/documents/upload` |
| GET | `/analyzer/documents` |
| POST | `/analyzer/resume-match` |
| GET | `/analyzer/results/{id}` |
| POST | `/analyzer/interview/questions` |
| POST | `/analyzer/interview/evaluate` |
| POST | `/analyzer/knowledge/query` |

## 10.3 Career AI Agent APIs

| Method | Endpoint |
|---|---|
| POST | `/agent/chat` |
| POST | `/agent/workflows` |
| GET | `/agent/workflows/{id}` |
| POST | `/agent/workflows/{id}/approve` |
| POST | `/agent/workflows/{id}/reject` |

All endpoints must implement input validation, error handling and appropriate response schemas.

---

# 11. User Interface Requirements

## 11.1 Main Navigation

The sidebar should contain only three primary product sections:

1. Dashboard
2. AI Career Analyzer
3. Career AI Agent

Settings and document upload controls can be placed in secondary navigation or within the relevant module.

## 11.2 Dashboard UI

Display:

- Application statistics.
- Application list.
- Upcoming interviews.
- Follow-up dates.
- Recent activity.

## 11.3 AI Career Analyzer UI

Use a workspace layout containing:

- Resume upload.
- Job description selection or input.
- Analyse button.
- Skill match report.
- Missing skill report.
- Interview preparation area.
- Document Q&A panel.

## 11.4 Career AI Agent UI

Use a conversational interface containing:

- Message input.
- Conversation history.
- Workflow progress.
- Proposed actions.
- Approval and rejection controls.
- Workflow results.

---

# 12. Non-Functional Requirements

## Performance

- Normal CRUD APIs should target sub-second response times locally.
- AI response times depend on model and provider.
- Large document processing should not block the main API process.
- Use pagination for application records.
- Limit document upload sizes.

## Security

- Use environment variables for secrets.
- Validate file types and file sizes.
- Prevent unsafe file paths.
- Validate API inputs.
- Avoid unrestricted SQL execution.
- Restrict agent tools to specific operations.
- Treat uploaded content as untrusted input.
- Protect against prompt injection.
- Never expose raw sensitive documents in logs.

## Privacy

- Keep sensitive documents local during initial development.
- Clearly disclose when external AI providers receive document content.
- Do not send offer letters or confidential employment documents to external services without reviewing data handling policies.
- Support deletion of stored documents and their associated records.
- Minimise personal information collection.

## Reliability

- Handle database and model provider errors.
- Validate AI outputs before storing them.
- Persist completed workflow results.
- Support recovery of interrupted agent workflows.
- Display meaningful errors.

---

# 13. Testing Strategy

## Backend

- Unit tests for business logic.
- API integration tests.
- Database CRUD tests.
- Input validation tests.
- File upload tests.

## Frontend

- Component tests.
- Form validation tests.
- Service tests.
- API integration tests.

## GenAI

- Prompt regression tests.
- Structured output validation.
- Hallucination checks.
- Document grounding tests.
- RAG retrieval evaluation.

## Agentic AI

- Workflow execution tests.
- Tool permission tests.
- Human approval tests.
- Workflow persistence tests.
- Retry and failure handling tests.

## End-to-End Scenarios

1. Create an application and view it on the dashboard.
2. Upload a resume and compare it with a job description.
3. Generate and evaluate interview questions.
4. Ask questions about uploaded career documents.
5. Execute an agent workflow and approve proposed tasks.

---

# 14. Development Roadmap

Target: Eight weeks at approximately ten development hours per week.

| Week | Development focus | Deliverable |
|---|---|---|
| 1 | FastAPI, SQLite, SQLAlchemy | Career APIs |
| 2 | Angular integration | Dashboard |
| 3 | Document parsing, prompts, LLM integration | Resume/JD Analyzer |
| 4 | Embeddings, ChromaDB, RAG | Document Q&A |
| 5 | LangChain and LangGraph | Agent workflow |
| 6 | Tool calling, memory, approval, MCP extension | Agent capabilities |
| 7 | Scikit-learn, RAGAS, Langfuse, testing | Evaluation and monitoring |
| 8 | Docker, GitHub Actions, documentation | Portfolio release |

The timeline is an estimate. Prioritise completing and testing each milestone over meeting the exact week.

---

# 15. MVP Acceptance Criteria

The initial release is complete when:

- The user can manage job applications.
- Dashboard statistics are accurate.
- Angular communicates with FastAPI.
- Resume and JD analysis works.
- AI output follows structured schemas.
- Document-based Q&A retrieves relevant content.
- The agent can execute a multi-step workflow.
- Human approval is required before consequential actions.
- Backend tests cover important operations.
- The application can be started using documented setup instructions.

---

# 16. Future Enhancements

These are optional extensions after the core product is stable:

- Multi-user authentication.
- PostgreSQL migration.
- MCP integrations with additional tools.
- Email draft and sending integrations.
- Calendar integration.
- Job portal integrations where officially supported.
- Advanced semantic job matching.
- Offer comparison.
- Cloud deployment.
- Voice-based interview practice.
- Advanced analytics.

---

# 17. Risks and Mitigation

| Risk | Mitigation |
|---|---|
| Limited hardware | Lightweight dependencies and external inference |
| LLM hallucinations | Grounding and structured validation |
| API usage limits | Provider abstraction and usage controls |
| Poor document extraction | Validation and extraction error handling |
| Prompt injection | Untrusted-input boundaries and restricted tools |
| Scope expansion | Three-module scope baseline |
| Overengineering | Modular monolith instead of microservices |
| Unreliable agents | Checkpointing, testing and human approval |
| Sensitive document exposure | Local-first storage and privacy controls |

---

# 18. Definition of Project Success

CareerOS AI is successful when:

1. It is useful for managing real job applications.
2. Resume/JD analysis produces relevant and evidence-based results.
3. RAG retrieves relevant career information with source references.
4. The agent executes a meaningful multi-step workflow.
5. Human approval controls consequential operations.
6. AI outputs are evaluated systematically.
7. The project has automated tests and clear documentation.
8. The application is demonstrable in a technical interview.

---

# 19. Final Product Strategy

CareerOS AI will be developed in three layers:

**Layer 1 — Full-stack application**

Career Dashboard using Angular, FastAPI, SQLAlchemy and SQLite/PostgreSQL.

**Layer 2 — Generative AI**

AI Career Analyzer using LLMs, prompt engineering, document parsing, embeddings, vector search and RAG.

**Layer 3 — Agentic AI**

Career AI Agent using LangGraph, tool calling, workflow persistence, human-in-the-loop and optional MCP integration.

The product will remain focused on three modules throughout the initial release.

**Guiding principle: Build fewer modules, but make each module technically meaningful, reliable and useful.**