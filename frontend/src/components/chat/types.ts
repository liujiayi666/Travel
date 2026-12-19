import type { ItineraryPreviewArtifact } from "@/data-provider/Conversations";

export interface ChatMessage {
  id?: string;
  role: "user" | "assistant";
  content: string;
  status?: "completed" | "cancelled";
  artifact?: ItineraryPreviewArtifact | null;
}
