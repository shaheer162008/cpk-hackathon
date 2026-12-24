"use client";

import {
  createContext,
  useContext,
  useEffect,
  useEffectEvent,
  useMemo,
  useReducer,
  type ReactNode,
} from "react";
import { mutate } from "swr";
import { api } from "@/lib/api";
import type { Alert, Camera, PipelineStatus, Report, Vehicle, VehicleList } from "@/lib/types";

const KEPT = 60;

type LiveState = {
  connected: boolean;
  /** The vehicles and alerts so far have been read once. */
  loaded: boolean;
  status: PipelineStatus | null;
  /** The newest vehicles of this session, newest first. */
  vehicles: Vehicle[];
  /** Alerts nobody has handled yet, newest first. */
  alerts: Alert[];
};

type Message =
  | { kind: "status"; data: PipelineStatus }
  | { kind: "vehicle"; data: Vehicle }
  | { kind: "alert"; data: Alert }
  | { kind: "report"; data: Report }
  | { kind: "report_deleted"; data: { report_id: string } }
  | { kind: "camera"; data: Camera }
  | { kind: "cleared"; data: null };

type Action =
  | Message
  | { kind: "connected"; data: boolean }
  | { kind: "loaded"; data: { vehicles: Vehicle[]; alerts: Alert[] } };

function put(list: Vehicle[], vehicle: Vehicle): Vehicle[] {
  const at = list.findIndex((v) => v.event_id === vehicle.event_id);
  if (at >= 0) return list.with(at, vehicle);
  return [vehicle, ...list].slice(0, KEPT);
}

function reduce(state: LiveState, action: Action): LiveState {
  switch (action.kind) {
    case "connected":
      return { ...state, connected: action.data };
    case "loaded": {
      const vehicles = [...action.data.vehicles]
        .reverse()
        .reduce<Vehicle[]>(
          (list, v) => (list.some((x) => x.event_id === v.event_id) ? list : put(list, v)),
          [],
        );
      return { ...state, loaded: true, vehicles, alerts: action.data.alerts };
    }
    case "status": {
      const newRun = action.data.run_id !== null && action.data.run_id !== state.status?.run_id;
      return {
        ...state,
        status: action.data,
        vehicles: newRun
          ? state.vehicles.filter((v) => v.run_id === action.data.run_id)
          : state.vehicles,
      };
    }
    case "vehicle": {
      // Details can arrive late for a vehicle of an earlier run. It is not a new entry.
      const known = state.vehicles.some((v) => v.event_id === action.data.event_id);
      // The same vehicle seen again changes its alert, it does not make another one.
      const alerts = state.alerts.some((a) => a.event.event_id === action.data.event_id)
        ? state.alerts.map((a) =>
            a.event.event_id === action.data.event_id ? { ...a, event: action.data } : a,
          )
        : state.alerts;
      if (!known && action.data.run_id !== state.status?.run_id) return { ...state, alerts };
      return { ...state, alerts, vehicles: put(state.vehicles, action.data) };
    }
    case "alert": {
      const others = state.alerts.filter((a) => a.alert_id !== action.data.alert_id);
      return {
        ...state,
        alerts: action.data.status === "open" ? [action.data, ...others] : others,
      };
    }
    case "report": {
      const { report_id, status } = action.data;
      if (status !== "caught") return state;
      return { ...state, alerts: state.alerts.filter((a) => a.report.report_id !== report_id) };
    }
    case "report_deleted":
      return {
        ...state,
        alerts: state.alerts.filter((a) => a.report.report_id !== action.data.report_id),
      };
    case "camera":
      return state;
    case "cleared":
      return { ...state, vehicles: [], alerts: [] };
  }
}

const Live = createContext<LiveState | null>(null);

/** One connection to the pipeline, shared by every page. Reconnects by itself. */
export function LiveProvider({ children }: { children: ReactNode }) {
  const [state, dispatch] = useReducer(reduce, {
    connected: false,
    loaded: false,
    status: null,
    vehicles: [],
    alerts: [],
  });

  const load = useEffectEvent(async () => {
    const status = await api<PipelineStatus>("pipeline");
    dispatch({ kind: "status", data: status });
    const run = status.run_id ? `&run_id=${status.run_id}` : "";
    const [{ vehicles }, { alerts }] = await Promise.all([
      api<VehicleList>(`vehicles?limit=${KEPT}${run}`),
      api<{ alerts: Alert[] }>("alerts?status=open"),
    ]);
    dispatch({ kind: "loaded", data: { vehicles, alerts } });
  });

  useEffect(() => {
    let socket: WebSocket | null = null;
    let timer: ReturnType<typeof setTimeout> | undefined;
    let wait = 500;
    let ended = false;

    async function connect() {
      try {
        const answer = await fetch("/api/live-ticket");
        if (answer.status === 401) return window.location.replace("/login");
        const { url } = (await answer.json()) as { url: string };
        if (ended) return;
        socket = new WebSocket(url);
        socket.onopen = () => {
          wait = 500;
          dispatch({ kind: "connected", data: true });
          load().catch(() => socket?.close());
        };
        socket.onmessage = (event: MessageEvent<string>) => {
          const message = JSON.parse(event.data) as Message;
          dispatch(message);
          if (message.kind.startsWith("report") || message.kind === "alert") {
            void mutate((key) => typeof key === "string" && key.startsWith("reports"));
          }
          if (message.kind === "camera") void mutate("cameras");
          if (message.kind === "cleared") {
            void mutate((key) => typeof key === "string" && !key.startsWith("cameras"));
          }
        };
        socket.onclose = retry;
      } catch {
        retry();
      }
    }

    function retry() {
      if (ended) return;
      dispatch({ kind: "connected", data: false });
      timer = setTimeout(connect, wait);
      wait = Math.min(wait * 2, 8000);
    }

    void connect();
    return () => {
      ended = true;
      clearTimeout(timer);
      socket?.close();
    };
  }, []);

  const value = useMemo(() => state, [state]);
  return <Live value={value}>{children}</Live>;
}

export function useLive(): LiveState {
  const live = useContext(Live);
  if (!live) throw new Error("useLive needs a LiveProvider");
  return live;
}

export function isWatching(status: PipelineStatus | null): boolean {
  return status?.state === "running" || status?.state === "reconnecting";
}
