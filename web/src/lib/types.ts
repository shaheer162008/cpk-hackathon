/** Mirrors pipeline/app/contracts.py. Change both together. */

export type VehicleType =
  "car" | "two_wheeler" | "three_wheeler" | "htv" | "van" | "pickup" | "emergency";

export type PlateStatus = "checking" | "read" | "unclear" | "missing";

export type Plate = { status: PlateStatus; text: string | null; confidence: number | null };

export type Details = {
  status: "pending" | "done" | "failed";
  make: string | null;
  model: string | null;
  colour: string | null;
  damage: string[];
  decoration: string[];
  /** A close-up of a damage or decoration, by its text. */
  pictures: Record<string, string>;
  certainty: "high" | "medium" | "low" | null;
  sample: boolean;
};

export type Vehicle = {
  event_id: string;
  camera_id: string;
  camera_name: string;
  run_id: string;
  side: string | null;
  first_seen_at: string;
  last_seen_at: string;
  vehicle_type: VehicleType;
  type_confidence: number;
  plate: Plate;
  wrong_way: boolean;
  notes: string[];
  images: {
    frame: string;
    vehicle: string;
    plate_annotated: string | null;
    plate: string | null;
  };
  details: Details;
  times_seen: number;
  delay_ms: number | null;
  final: boolean;
};

export type VehicleList = { vehicles: Vehicle[]; total: number };

export type Direction = "towards" | "away" | "left_to_right" | "right_to_left" | "any";

export type Side = {
  side_id: string;
  name: string;
  direction: Direction;
  zone: [number, number][];
};

export type Camera = {
  camera_id: string;
  name: string;
  source_kind: "video" | "rtsp";
  source_label: string;
  sides: Side[];
  reverse: boolean;
  /** Plays once each time somebody logs in. Several play one after the other. */
  play_at_login: boolean;
  /** The lines follow the traffic. False once the operator has drawn them. */
  road_auto: boolean;
  /** How many vehicles the lines were learned from. */
  road_vehicles: number;
  is_default: boolean;
};

export type CameraList = { cameras: Camera[]; videos_allowed: boolean };

export type ReportInput = {
  plate?: string | null;
  vehicle_type?: VehicleType | null;
  make?: string | null;
  model?: string | null;
  colour?: string | null;
  note?: string | null;
  event_id?: string | null;
};

export type Report = Required<ReportInput> & {
  report_id: string;
  status: "searching" | "caught";
  created_at: string;
  caught_at: string | null;
  sightings: number;
  last_seen_at: string | null;
  last_seen_camera: string | null;
};

export type Alert = {
  alert_id: string;
  level: "exact" | "possible";
  status: "open" | "confirmed" | "dismissed" | "past";
  created_at: string;
  handled_at: string | null;
  report: Report;
  event: Vehicle;
};

/** "ready" means that it works and has nothing to do. */
export type ServiceState = "off" | "ready" | "starting" | "running" | "error";

export type PipelineStatus = {
  state: "idle" | "starting" | "running" | "reconnecting" | "error";
  camera_id: string | null;
  camera_name: string | null;
  run_id: string | null;
  /** The video plays one time and then stops, instead of in a loop. */
  once: boolean;
  started_at: string | null;
  fps: number;
  delay_ms: number;
  counted: number;
  device: string | null;
  detail: string | null;
  detection: ServiceState;
  plates: ServiceState;
  details: ServiceState;
  details_detail: string | null;
};

export type Stats = {
  vehicles: number;
  wrong_way: number;
  type_confidence: number | null;
  plate_confidence: number | null;
  delay_ms: number | null;
  max_delay_ms: number | null;
  by_type: Partial<Record<VehicleType, number>>;
  by_plate: Partial<Record<PlateStatus, number>>;
  by_camera: Record<string, number>;
  by_colour: Record<string, number>;
  by_make: Record<string, number>;
  /** Make and model together, such as "Suzuki Mehran". */
  by_model: Record<string, number>;
  by_hour: Record<string, number>;
  by_minute: Record<string, number>;
  reports: { total: number; searching: number; caught: number; found: number };
  open_alerts: number;
};
