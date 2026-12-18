export type Direction = 'a_to_b' | 'b_to_a';
export type CameraState = 'connecting' | 'online' | 'degraded' | 'offline' | 'stopped' | 'stopping';

export interface PageResponse<T> {
  items: T[];
  total: number;
  offset: number;
  limit: number;
}

export interface Camera {
  id: string;
  name: string;
  source_display: string;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface CameraRuntimeStatus {
  camera_id: string;
  state: CameraState;
  reconnect_count: number;
  dropped_frames: number;
  frames_processed: number;
  fps: number;
  average_latency_ms: number;
  last_error: string | null;
}

export interface VirtualLine {
  id: string;
  camera_id: string;
  name: string;
  start_normalized: [number, number];
  end_normalized: [number, number];
  enabled_directions: Direction[];
  dead_band_px: number;
  confirmation_observations: number;
  cooldown_seconds: number;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface CrossingEvent {
  event_id: string;
  camera_id: string;
  line_id: string;
  camera_session_id: string;
  track_id: number;
  direction: Direction;
  crossed_at: string;
  confirmed_at: string;
  confidence: number;
}

export interface DirectionStats {
  a_to_b: number;
  b_to_a: number;
  total: number;
}

export interface User {
  id: string;
  username: string;
  role: 'admin' | 'operator' | 'viewer';
  is_active: boolean;
}

export interface ModelVersion {
  version_id: string;
  model_id: string;
  architecture: string;
  version: string;
  artifact_path: string;
  is_active: boolean;
  evaluation_status: 'passed' | 'failed' | 'pending';
  sha256: string;
  code_license: string;
  weights_license: string;
  dataset_versions: string[];
  created_at: string;
  activated_at: string | null;
}
