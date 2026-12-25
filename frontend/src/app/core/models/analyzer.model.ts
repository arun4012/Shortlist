export interface ResumeRead {
  id: number;
  file_name: string;
  version: number;
  uploaded_at: string;
  character_count: number;
}

export interface DocumentRead {
  id: number;
  file_name: string;
  file_type: string;
  uploaded_at: string;
  character_count: number;
}

export interface JobDescriptionAnalysisOutput {
  summary: string;
  requirements: string[];
  technical_skills: string[];
  experience_requirements: string[];
  responsibilities: string[];
  limitations: string[];
}

export type MatchedEvidenceLevel =
  | 'demonstrated_experience'
  | 'self_reported'
  | 'currently_learning';

export type MissingEvidenceLevel = 'not_evidenced' | 'insufficiently_evidenced';

export interface SkillMatchItem {
  skill: string;
  evidence_level: MatchedEvidenceLevel;
  evidence: string;
}

export interface MissingSkillItem {
  skill: string;
  evidence_level: MissingEvidenceLevel;
  reason: string;
}

export interface ResumeMatchOutput {
  jd_extraction: JobDescriptionAnalysisOutput;
  resume_summary: string;
  job_description_summary: string;
  matching_skills: SkillMatchItem[];
  missing_skills: MissingSkillItem[];
  experience_alignment: string;
  relevant_keywords: string[];
  resume_improvement_suggestions: string[];
  interview_preparation_topics: string[];
  analysis_limitations: string[];
}

export interface ResumeMatchRequest {
  resume_id: number;
  job_application_id?: number | null;
  job_description?: string | null;
}

export interface AnalysisResultSummary {
  id: number;
  resume_id: number | null;
  job_application_id: number | null;
  analysis_type: string;
  created_at: string;
}

export interface AnalysisResultRead extends AnalysisResultSummary {
  analysis_result: ResumeMatchOutput;
}

export type QuestionCategory = 'technical' | 'behavioural' | 'scenario' | 'skill_gap';
export type QuestionDifficulty = 'easy' | 'medium' | 'hard';

export interface InterviewQuestionsRequest {
  job_application_id?: number | null;
  job_description?: string | null;
  resume_id?: number | null;
  analysis_result_id?: number | null;
  categories?: QuestionCategory[];
  question_count?: number;
}

export interface CriterionFeedback {
  assessment: string;
  strengths: string[];
  weaknesses: string[];
}

export interface InterviewEvaluationOutput {
  relevance: CriterionFeedback;
  technical_accuracy: CriterionFeedback;
  clarity: CriterionFeedback;
  completeness: CriterionFeedback;
  practical_knowledge: CriterionFeedback;
  strengths: string[];
  weaknesses: string[];
  improvement_suggestions: string[];
  evaluation_score: number | null;
}

export interface InterviewAnswerRead {
  id: number;
  question_id: number;
  answer: string;
  feedback: InterviewEvaluationOutput;
  evaluation_score: number | null;
  created_at: string;
}

export interface InterviewQuestionRead {
  id: number;
  session_id: number;
  question: string;
  category: QuestionCategory;
  difficulty: QuestionDifficulty;
  answers: InterviewAnswerRead[];
}

export interface InterviewSessionSummary {
  id: number;
  job_application_id: number | null;
  session_type: string;
  question_count: number;
  created_at: string;
}

export interface InterviewSessionRead {
  id: number;
  job_application_id: number | null;
  session_type: string;
  created_at: string;
  questions: InterviewQuestionRead[];
}

export interface KnowledgeQueryRequest {
  question: string;
  top_k?: number;
  min_relevance?: number;
}

export interface KnowledgeSourceReference {
  source_id: string;
  document_id: number;
  file_name: string;
  file_type: string;
  chunk_index: number;
  relevance_score: number;
  excerpt: string;
}

export interface KnowledgeQueryResponse {
  question: string;
  answer: string;
  has_sufficient_context: boolean;
  sources: KnowledgeSourceReference[];
}
