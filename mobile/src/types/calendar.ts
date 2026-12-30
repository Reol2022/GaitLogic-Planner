export interface CalendarSession {
  planned_workout_id: number
  session_index: number
  planned_content: string
  planned_distance_km: number | string | null
  target_pace_text: string | null
}

export interface CalendarDay {
  date: string
  weekday?: string
  planned_workout_id: number | null
  planned_content: string | null
  planned_distance_km: number | string | null
  main_type: string | null
  status_normalized?: string
  actual_distance_km?: number | string | null
  avg_pace_seconds_per_km?: number | null
  avg_heart_rate?: number | null
  rpe?: number | null
  review_note?: string | null
  has_garmin_activity?: boolean
  day_state?: 'planned_completed' | 'planned_partial' | 'planned_missed' | 'planned_upcoming' | 'unplanned_activity' | 'confirmed_rest' | 'no_plan_no_record'
  has_plan?: boolean
  has_confirmed_rest?: boolean
  actual_activity_count?: number
  activity_summary?: string | null
  total_duration_seconds?: number | null
  moving_time_seconds?: number | null
  pace_basis?: 'timer' | 'moving' | 'log' | 'mixed' | 'unknown' | null
  sessions?: CalendarSession[]
}

export interface CalendarSummary {
  planned_distance_km: number | string
  actual_distance_km: number | string
  completion_rate: number | string
  completed_days: number
  missed_days: number
  training_days?: number
  total_activities?: number
  planned_days?: number
  planned_completed_days?: number
}

export interface TrainingCalendar {
  month: string
  days: CalendarDay[]
  summary?: CalendarSummary
}
