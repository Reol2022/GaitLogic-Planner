import type { CoachPresentation, FollowUpRef } from "../utils/coachPresentation"
export interface User { id: number; username: string; nickname?: string | null; role: string; status: string }
export interface Conversation { id: string; title: string; status: string; message_count: number; is_default?: boolean }
export interface EvidenceRef {
  title?: string; source_title?: string; section?: string; excerpt?: string;
  evidence_level?: string; doi?: string; knowledge_version?: string;
  applicability_notes?: string[]; conflict_notices?: string[]; limitations?: string[]
}
export interface Message { id: string; role: string; content: string | null; status: string; sequence_no: number;
  lifecycle?: string; progress?: Progress; evidence_refs?: EvidenceRef[];
  created_at?: string; completed_at?: string | null;
  presentation?: CoachPresentation | null; follow_up?: FollowUpRef | null; plan_job_id?: number | null;
  warnings: Array<{ code: string; message: string }>; limitations: Array<{ code: string; message: string }> }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface Progress { stage: string; sequence: number; terminal: boolean; summary: Array<{ code: string; message: string; count?: number | null }> }
export interface TurnStatus { message_id?: string; message_status: string; client_turn_id: string; lifecycle?: string; progress: Progress }
export interface MessageResult { conversation_id: string; message_id: string; status: string; lifecycle?: string; content: string | null;
  response?: { presentation?: CoachPresentation | null; warnings?: Array<{code: string; message: string}>; limitations?: Array<{code: string; message: string}>; knowledge_references?: EvidenceRef[] } | null }
