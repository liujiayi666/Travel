import type { Interrupt } from "@ag-ui/core";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { BudgetConflictCard } from "./BudgetConflictCard";

const interrupt: Interrupt = {
  id: "budget-interrupt-1",
  reason: "budget_conflict",
  message: "当前方案超出预算。",
  metadata: {
    budget: "5000",
    currency: "CNY",
    estimated_total: "6200",
    over_by: "1200",
  },
};

describe("BudgetConflictCard", () => {
  it("resolves by accepting the estimated budget", async () => {
    const user = userEvent.setup();
    const onResolve = vi.fn();

    render(
      <BudgetConflictCard
        interrupt={interrupt}
        onResolve={onResolve}
      />,
    );

    await user.click(
      screen.getByRole("button", {
        name: "Use 6200 CNY",
      }),
    );

    expect(onResolve).toHaveBeenCalledWith(
      "budget-interrupt-1",
      "resolved",
      {
        action: "raise_budget",
        new_budget: "6200",
      },
    );
  });

  it("resolves by keeping the current budget", async () => {
    const user = userEvent.setup();
    const onResolve = vi.fn();

    render(
      <BudgetConflictCard
        interrupt={interrupt}
        onResolve={onResolve}
      />,
    );

    await user.click(
      screen.getByRole("button", {
        name: "Keep budget",
      }),
    );

    expect(onResolve).toHaveBeenCalledWith(
      "budget-interrupt-1",
      "resolved",
      {
        action: "keep_budget",
      },
    );
  });

  it("cancels the interrupted plan", async () => {
    const user = userEvent.setup();
    const onResolve = vi.fn();

    render(
      <BudgetConflictCard
        interrupt={interrupt}
        onResolve={onResolve}
      />,
    );

    await user.click(
      screen.getByRole("button", {
        name: "Cancel",
      }),
    );

    expect(onResolve).toHaveBeenCalledWith(
      "budget-interrupt-1",
      "cancelled",
      undefined,
    );
  });
});
