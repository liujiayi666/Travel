import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { ChatHeader } from "./ChatHeader";

describe("ChatHeader", () => {
  it("composes title, leading action and trailing actions", () => {
    render(
      <ChatHeader
        title="杭州三日行程"
        leadingAction={<button type="button">Back</button>}
        actions={<button type="button">More</button>}
      />,
    );

    expect(
      screen.getByRole("heading", {
        level: 1,
        name: "杭州三日行程",
      }),
    ).toBeVisible();
    expect(
      screen.getByRole("button", { name: "Back" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "More" }),
    ).toBeInTheDocument();
  });
});
