import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import type { ItineraryPreviewArtifact } from "@/data-provider/Conversations";

import { ItineraryPreviewCard } from "./ItineraryPreviewCard";

const artifact: ItineraryPreviewArtifact = {
  type: "itinerary_preview",
  schemaVersion: 1,
  coordinateSystem: "gcj02",
  mapStatus: "unavailable",
  title: "京都三日",
  destination: "京都",
  currency: "CNY",
  travelers: 2,
  budget: 5000,
  estimatedTotal: 3200,
  warnings: [{ code: "budget_warning", message: "第二日费用偏高" }],
  days: [
    {
      dayNumber: 1,
      itineraryDate: null,
      title: "东山漫步",
      stops: [
        {
          id: "1-1",
          order: 1,
          timeOfDay: "morning",
          title: "清水寺",
          description: "从清水舞台俯瞰京都。",
          locationLabel: "清水寺",
          coordinate: null,
        },
      ],
    },
    {
      dayNumber: 2,
      itineraryDate: null,
      title: "岚山一日",
      stops: [
        {
          id: "2-1",
          order: 1,
          timeOfDay: "morning",
          title: "竹林小径",
          description: "清晨穿过岚山竹林。",
          locationLabel: "岚山",
          coordinate: null,
        },
      ],
    },
  ],
};

describe("ItineraryPreviewCard", () => {
  it("switches days and keeps route data in a readable fallback", async () => {
    const user = userEvent.setup();
    render(<ItineraryPreviewCard artifact={artifact} />);

    expect(screen.getByText("东山漫步")).toBeInTheDocument();
    expect(screen.getByText("地图位置待解析")).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Day 2" }));

    expect(screen.getByText("岚山一日")).toBeInTheDocument();
    expect(screen.getByText("竹林小径")).toBeInTheDocument();
    expect(screen.queryByText("清水寺", { selector: "strong" })).not.toBeInTheDocument();
  });

  it("expands every day and exposes itinerary warnings", async () => {
    const user = userEvent.setup();
    render(<ItineraryPreviewCard artifact={artifact} />);

    expect(screen.getByText("1 条行程提醒")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "查看完整行程" }));

    expect(screen.getByRole("button", { name: "收起完整行程" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
    expect(screen.getAllByText("岚山一日")).toHaveLength(1);
    expect(screen.getAllByText("清水寺", { selector: "strong" })).toHaveLength(2);
  });
});
