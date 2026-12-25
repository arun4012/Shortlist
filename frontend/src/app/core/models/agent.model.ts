export type MessageRole = 'user' | 'assistant' | 'system';

export interface AiMessageRead {
  id: number;
  conversation_id: number;
  role: MessageRole;
  message: string;
  created_at: string;
}

export interface AiConversationSummary {
  id: number;
  title: string;
  created_at: string;
  updated_at: string;
}

export interface AiConversationDetail extends AiConversationSummary {
  messages: AiMessageRead[];
}

export interface AgentChatRequest {
  message: string;
  conversation_id?: number | null;
}

export interface AgentChatResponse {
  conversation_id: number;
  user_message: AiMessageRead;
  assistant_message: AiMessageRead;
  tools_used: string[];
}

export type WorkflowStatus =
  | 'pending'
  | 'running'
  | 'awaiting_approval'
  | 'approved'
  | 'rejected'
  | 'completed'
  | 'failed';

export type LearningTaskStatus = 'pending' | 'in_progress' | 'completed';

export interface ProposedLearningTask {
  title: string;
  description: string;
  due_date: string | null;
}

export interface PreparationDayPlan {
  day: number;
  focus: string;
  activities: string[];
}

export interface WorkflowStartRequest {
  workflow_type?: 'job_opportunity_preparation';
  job_application_id?: number | null;
  job_description?: string | null;
  resume_id?: number | null;
  days?: number;
}

export interface WorkflowApprovalRequest {
  approved_task_indices?: number[] | null;
  decision_note?: string | null;
}

export interface AgentWorkflowResultData {
  steps_completed?: string[];
  resume_summary?: string;
  matching_skills?: Array<{ skill: string; evidence_level: string; evidence: string }>;
  missing_skills?: Array<{ skill: string; evidence_level: string; reason: string }>;
  career_notes_used?: Array<{
    document_id: number;
    file_name: string;
    relevance_score: number;
    excerpt: string;
  }>;
  interview_questions?: Array<{ question: string; category: string; difficulty: string }>;
  learning_recommendations?: string[];
  preparation_plan?: PreparationDayPlan[];
  proposed_tasks?: ProposedLearningTask[];
  saved_task_ids?: number[];
  decision_note?: string | null;
  error?: string | null;
}

export interface AgentWorkflowRunSummary {
  id: number;
  workflow_type: string;
  workflow_status: WorkflowStatus;
  created_at: string;
  completed_at: string | null;
}

export interface AgentWorkflowRunRead extends AgentWorkflowRunSummary {
  input_data: Record<string, unknown>;
  result_data: AgentWorkflowResultData | null;
}

export interface LearningTaskRead {
  id: number;
  title: string;
  description: string | null;
  related_job_id: number | null;
  due_date: string | null;
  status: LearningTaskStatus;
  created_at: string;
  completed_at: string | null;
}
