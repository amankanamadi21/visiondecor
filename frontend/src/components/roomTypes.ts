import type { IconName } from "./Icon";
import type { RoomType, SessionStatus } from "../api/types";

export const ROOM_TYPE_META: Record<RoomType, { label: string; icon: IconName }> = {
  living_room: { label: "Living room", icon: "sofa" },
  bedroom: { label: "Bedroom", icon: "bed" },
  office: { label: "Home office", icon: "monitor" },
  study_room: { label: "Study room", icon: "book" },
  other: { label: "Other room", icon: "grid" },
};

export function roomLabel(roomType: RoomType | null): string {
  return roomType ? ROOM_TYPE_META[roomType].label : "Room";
}

export function roomIcon(roomType: RoomType | null): IconName {
  return roomType ? ROOM_TYPE_META[roomType].icon : "grid";
}

export const STATUS_LABEL: Record<SessionStatus, string> = {
  draft: "Draft",
  analyzing: "Analysing",
  ready: "Ready",
  error: "Error",
};

export function formatMoney(currency: string, amount: number): string {
  return `${currency === "INR" ? "₹" : `${currency} `}${Math.round(amount).toLocaleString("en-IN")}`;
}
